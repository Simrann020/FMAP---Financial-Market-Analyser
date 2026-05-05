"""
PyTorch LSTM binary classifier — next-day price direction (up=1 / down=0).

Input  : 30-day rolling window of [close, volume, rsi_14, macd, bb_upper, bb_lower]
Output : probability of next-day close > current close

Training logs hyperparameters, AUC, F1, and model artifact to MLflow.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
import mlflow

from ml.mlflow_safe import log_pytorch_model
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.preprocessing import MinMaxScaler
from torch.utils.data import DataLoader, TensorDataset

# ── Config ────────────────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
FEATURE_COLS = ["close", "volume", "rsi_14", "macd", "bb_upper", "bb_lower"]
WINDOW_SIZE = int(os.getenv("LSTM_WINDOW_SIZE", "30"))
HIDDEN_SIZE = int(os.getenv("LSTM_HIDDEN_SIZE", "64"))
NUM_LAYERS = int(os.getenv("LSTM_NUM_LAYERS", "2"))
DROPOUT = float(os.getenv("LSTM_DROPOUT", "0.2"))
EPOCHS = int(os.getenv("LSTM_EPOCHS", "50"))
BATCH_SIZE = int(os.getenv("LSTM_BATCH_SIZE", "32"))
LR = float(os.getenv("LSTM_LR", "0.001"))
TRAIN_RATIO = 0.80
MIN_ROWS = WINDOW_SIZE + 10


def _resolve_gold_db() -> str:
    raw = os.getenv("DBT_DUCKDB_PATH", "fmap_gold.duckdb")
    p = Path(raw)
    if p.is_absolute() and p.exists():
        return str(p)
    if p.exists():
        return str(p.resolve())
    candidate = _PROJECT_ROOT / "dbt" / p
    return str(candidate)


def _setup_mlflow() -> None:
    uri = os.getenv("MLFLOW_TRACKING_URI", str(_PROJECT_ROOT / "mlruns"))
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("fmap_lstm_direction")


# ── Data loading ──────────────────────────────────────────────────────────────

def load_features(ticker: str) -> pd.DataFrame:
    """Load technical indicator features for one ticker from the gold layer."""
    sql = """
        SELECT ticker, timestamp, close, volume,
               rsi_14, macd, bb_upper, bb_lower,
               log_return
        FROM main_reporting.mart_technical_indicators
        WHERE ticker = ?
          AND rsi_14    IS NOT NULL
          AND macd      IS NOT NULL
          AND bb_upper  IS NOT NULL
          AND bb_lower  IS NOT NULL
        ORDER BY timestamp
    """
    with duckdb.connect(_resolve_gold_db(), read_only=True) as conn:
        return conn.execute(sql, [ticker]).df()


def make_sequences(
    df: pd.DataFrame,
    window: int = WINDOW_SIZE,
) -> tuple[np.ndarray, np.ndarray, MinMaxScaler]:
    """
    Scale features and build (X, y) windows.

    y[i] = 1 if close[i + window + 1] > close[i + window], else 0.
    """
    scaler = MinMaxScaler()
    scaled = scaler.fit_transform(df[FEATURE_COLS].values)

    # next-day direction label
    close = df["close"].values
    labels = (np.roll(close, -1) > close).astype(np.float32)
    labels[-1] = 0  # last row has no future — zero-out

    X, y = [], []
    for i in range(len(scaled) - window - 1):
        X.append(scaled[i : i + window])
        y.append(labels[i + window])

    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32), scaler


# ── Model ─────────────────────────────────────────────────────────────────────

class LSTMClassifier(nn.Module):
    def __init__(
        self,
        input_size: int = len(FEATURE_COLS),
        hidden_size: int = HIDDEN_SIZE,
        num_layers: int = NUM_LAYERS,
        dropout: float = DROPOUT,
    ) -> None:
        super().__init__()
        self.lstm = nn.LSTM(
            input_size, hidden_size, num_layers,
            batch_first=True, dropout=dropout if num_layers > 1 else 0.0,
        )
        self.head = nn.Sequential(
            nn.Linear(hidden_size, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, 1),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, (h_n, _) = self.lstm(x)
        return self.head(h_n[-1]).squeeze(-1)


# ── Training ──────────────────────────────────────────────────────────────────

def _evaluate(model: LSTMClassifier, loader: DataLoader, device: torch.device) -> dict[str, float]:
    model.eval()
    all_probs, all_labels = [], []
    with torch.no_grad():
        for xb, yb in loader:
            probs = model(xb.to(device)).cpu().numpy()
            all_probs.extend(probs)
            all_labels.extend(yb.numpy())
    probs_arr = np.array(all_probs)
    labels_arr = np.array(all_labels, dtype=int)
    preds = (probs_arr >= 0.5).astype(int)
    if len(np.unique(labels_arr)) < 2:
        return {"auc": float("nan"), "f1": float(f1_score(labels_arr, preds, zero_division=0))}
    return {
        "auc": float(roc_auc_score(labels_arr, probs_arr)),
        "f1":  float(f1_score(labels_arr, preds, zero_division=0)),
    }


def train(ticker: str) -> dict[str, Any]:
    """
    Train the LSTM for one ticker and log the run to MLflow.

    Returns a dict with run_id, val_auc, val_f1.
    """
    _setup_mlflow()

    df = load_features(ticker)
    if len(df) < MIN_ROWS:
        print(f"[{ticker}] only {len(df)} rows (need ≥ {MIN_ROWS}). Skipping.")
        return {"ticker": ticker, "skipped": True, "reason": "insufficient_data"}

    X, y, scaler = make_sequences(df)
    if len(X) < 4:
        print(f"[{ticker}] only {len(X)} sequences after windowing. Skipping.")
        return {"ticker": ticker, "skipped": True, "reason": "insufficient_sequences"}

    split = int(len(X) * TRAIN_RATIO)
    X_tr, X_val = X[:split], X[split:]
    y_tr, y_val = y[:split], y[split:]

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    tr_loader = DataLoader(
        TensorDataset(torch.from_numpy(X_tr), torch.from_numpy(y_tr)),
        batch_size=BATCH_SIZE, shuffle=True,
    )
    val_loader = DataLoader(
        TensorDataset(torch.from_numpy(X_val), torch.from_numpy(y_val)),
        batch_size=BATCH_SIZE,
    )

    model = LSTMClassifier().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    criterion = nn.BCELoss()

    params = {
        "ticker": ticker, "window_size": WINDOW_SIZE, "hidden_size": HIDDEN_SIZE,
        "num_layers": NUM_LAYERS, "dropout": DROPOUT, "epochs": EPOCHS,
        "batch_size": BATCH_SIZE, "lr": LR, "train_rows": len(X_tr), "val_rows": len(X_val),
    }

    best_auc = 0.0
    best_state: dict | None = None

    with mlflow.start_run(run_name=f"lstm_{ticker}") as run:
        mlflow.log_params(params)

        for epoch in range(EPOCHS):
            model.train()
            epoch_loss = 0.0
            for xb, yb in tr_loader:
                optimizer.zero_grad()
                loss = criterion(model(xb.to(device)), yb.to(device))
                loss.backward()
                optimizer.step()
                epoch_loss += loss.item()

            metrics = _evaluate(model, val_loader, device)
            mlflow.log_metrics(
                {"train_loss": epoch_loss / len(tr_loader), **{f"val_{k}": v for k, v in metrics.items()}},
                step=epoch,
            )

            if not np.isnan(metrics["auc"]) and metrics["auc"] > best_auc:
                best_auc = metrics["auc"]
                best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

            if (epoch + 1) % 10 == 0:
                print(f"  [{ticker}] epoch {epoch+1:3d}/{EPOCHS}  loss={epoch_loss/len(tr_loader):.4f}  "
                      f"val_auc={metrics['auc']:.4f}  val_f1={metrics['f1']:.4f}")

        if best_state:
            model.load_state_dict(best_state)

        final = _evaluate(model, val_loader, device)
        mlflow.log_metrics({"best_val_auc": final["auc"], "best_val_f1": final["f1"]})
        log_pytorch_model(
            model,
            name="lstm_model",
            registered_model_name=f"lstm_direction_{ticker.replace('-', '_')}",
        )

        print(f"[{ticker}] Training complete — val_auc={final['auc']:.4f}  val_f1={final['f1']:.4f}  "
              f"run_id={run.info.run_id}")
        return {"ticker": ticker, "run_id": run.info.run_id, **final}


def train_all_tickers() -> list[dict[str, Any]]:
    tickers = [t.strip().upper() for t in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",") if t.strip()]
    return [train(t) for t in tickers]


if __name__ == "__main__":
    results = train_all_tickers()
    for r in results:
        print(r)
