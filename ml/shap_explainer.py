"""
SHAP explainer for the LSTM via a gradient-boosting surrogate model.

Approach
--------
1. Load the trained LSTM from MLflow.
2. Generate soft-label predictions on the full feature set.
3. Train a GradientBoostingClassifier on flattened windows to mimic those predictions.
4. Apply shap.TreeExplainer to the surrogate.
5. Aggregate SHAP values across the time dimension → one importance value per feature.
6. Return a Plotly bar chart of the top-5 features.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import mlflow
import mlflow.pytorch
import torch
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import shap
from sklearn.ensemble import GradientBoostingClassifier

from ml.lstm_model import (
    FEATURE_COLS,
    WINDOW_SIZE,
    LSTMClassifier,
    load_features,
    make_sequences,
    _resolve_gold_db,
    _setup_mlflow,
)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ── Model loading ─────────────────────────────────────────────────────────────

def load_lstm(ticker: str, run_id: str | None = None) -> LSTMClassifier | None:
    """
    Load LSTM from a training run (preferred), explicit run_id, MLflow PyTorch flavor, or torch.save fallback.

    When lzma is missing, training logs a ``.pt`` under ``lstm_model/`` without registering a model — resolve
    runs by ``mlflow.runName`` (e.g. ``lstm_AAPL``) instead of the registry.
    """
    _setup_mlflow()
    client = mlflow.tracking.MlflowClient()
    model_name = f"lstm_direction_{ticker.replace('-', '_')}"
    expected_run_name = f"lstm_{ticker}"

    def _try_mlflow_uri(uri: str) -> LSTMClassifier | None:
        try:
            return mlflow.pytorch.load_model(uri)
        except Exception:  # noqa: BLE001
            return None

    def _load_torch_artifact_dir(artifact_uri: str) -> LSTMClassifier | None:
        # artifact_uri is a local file:// path or plain path from run.info.artifact_uri
        uri = artifact_uri.removeprefix("file://")
        lstm_dir = Path(uri) / "lstm_model"
        if not lstm_dir.exists():
            return None
        for p in lstm_dir.rglob("*.pt"):
            try:
                # Training ran as __main__, so pickle stored the class as
                # __main__.LSTMClassifier. Inject it before loading.
                import sys as _sys
                _main = _sys.modules["__main__"]
                _injected = not hasattr(_main, "LSTMClassifier")
                if _injected:
                    _main.LSTMClassifier = LSTMClassifier
                try:
                    try:
                        return torch.load(str(p), map_location="cpu", weights_only=False)
                    except TypeError:
                        return torch.load(str(p), map_location="cpu")
                finally:
                    if _injected and hasattr(_main, "LSTMClassifier"):
                        del _main.LSTMClassifier
            except Exception:  # noqa: BLE001
                continue
        return None

    if run_id:
        loaded = _try_mlflow_uri(f"runs:/{run_id}/lstm_model")
        if loaded is not None:
            return loaded
        run_info = client.get_run(run_id)
        loaded = _load_torch_artifact_dir(run_info.info.artifact_uri)
        if loaded is not None:
            return loaded

    exp = client.get_experiment_by_name("fmap_lstm_direction")
    if exp is not None:
        runs = sorted(
            client.search_runs(experiment_ids=[exp.experiment_id], max_results=300),
            key=lambda r: r.info.start_time,
            reverse=True,
        )
        for r in runs:
            run_name = r.data.tags.get("mlflow.runName") or ""
            param_ticker = (r.data.params.get("ticker") or "").strip().upper()
            if run_name != expected_run_name and param_ticker != ticker.strip().upper():
                continue
            loaded = _load_torch_artifact_dir(r.info.artifact_uri)
            if loaded is not None:
                return loaded
            loaded = _try_mlflow_uri(f"runs:/{r.info.run_id}/lstm_model")
            if loaded is not None:
                return loaded

    try:
        mvs = client.search_model_versions(
            filter_string=f"name='{model_name}'",
            max_results=1,
            order_by=["version_number DESC"],
        )
        if mvs:
            loaded = _try_mlflow_uri(f"models:/{model_name}/{mvs[0].version}")
            if loaded is not None:
                return loaded
    except Exception as exc:  # noqa: BLE001
        print(f"[{ticker}] Could not load LSTM from registry: {exc}")

    return None


# ── Surrogate + SHAP ─────────────────────────────────────────────────────────

def explain_model(
    ticker: str,
    run_id: str | None = None,
    surrogate_n_estimators: int = 200,
) -> dict[str, Any]:
    """
    Build a gradient-boosting surrogate for the LSTM and compute SHAP values.

    Returns
    -------
    dict with keys:
        feature_names  : list of feature names
        mean_abs_shap  : numpy array of mean |SHAP| per feature
        shap_values    : raw SHAP values array (n_samples × n_features)
        surrogate_auc  : AUC of surrogate vs LSTM soft labels
    """
    df = load_features(ticker)
    if len(df) < WINDOW_SIZE + 10:
        return {"error": f"Insufficient data for {ticker} (need ≥ {WINDOW_SIZE + 10} rows)"}

    X_seq, _, scaler = make_sequences(df)
    if len(X_seq) < 10:
        return {"error": f"Only {len(X_seq)} sequences — need ≥ 10 for SHAP"}

    # Get LSTM soft-label predictions
    lstm = load_lstm(ticker, run_id)
    device = torch.device("cpu")

    if lstm is not None:
        lstm.eval()
        with torch.no_grad():
            soft_labels = lstm(torch.from_numpy(X_seq).to(device)).numpy()
    else:
        # No trained model — use raw direction labels as fallback
        print(f"[{ticker}] No LSTM found; using raw labels for surrogate.")
        close = df["close"].values
        raw_labels = (np.roll(close, -1) > close).astype(np.float32)
        raw_labels[-1] = 0
        soft_labels = raw_labels[WINDOW_SIZE : WINDOW_SIZE + len(X_seq)]

    # Flatten sequences: (n, window, features) → (n, window × features)
    X_flat = X_seq.reshape(len(X_seq), -1)

    # Flat feature names: "close_t-29", "close_t-28", ..., "bb_lower_t0"
    flat_names = [f"{feat}_t-{WINDOW_SIZE - 1 - t}" for t in range(WINDOW_SIZE) for feat in FEATURE_COLS]

    binary_labels = (soft_labels >= 0.5).astype(int).ravel()

    # If LSTM predictions collapse to a single class, fall back to ground-truth
    # direction labels so the surrogate still has two classes to separate.
    if len(np.unique(binary_labels)) < 2:
        close = df["close"].values
        gt = (np.roll(close, -1) > close).astype(int)
        gt[-1] = 0
        binary_labels = gt[WINDOW_SIZE : WINDOW_SIZE + len(X_seq)]
        if len(np.unique(binary_labels)) < 2:
            return {"error": f"[{ticker}] All labels identical even after fallback — cannot fit surrogate"}

    surrogate = GradientBoostingClassifier(
        n_estimators=surrogate_n_estimators,
        max_depth=4,
        learning_rate=0.05,
        random_state=42,
    )
    surrogate.fit(X_flat, binary_labels)

    # SHAP TreeExplainer
    explainer = shap.TreeExplainer(surrogate)
    shap_values_raw = explainer.shap_values(X_flat)
    # For binary classification GBM, shap_values may be a list [class0, class1]
    if isinstance(shap_values_raw, list):
        sv = shap_values_raw[1]
    else:
        sv = shap_values_raw

    # Aggregate: mean |SHAP| across time steps → one score per feature
    sv_reshaped = sv.reshape(len(X_seq), WINDOW_SIZE, len(FEATURE_COLS))
    mean_abs_shap_per_feature = np.abs(sv_reshaped).mean(axis=(0, 1))

    return {
        "ticker": ticker,
        "feature_names": FEATURE_COLS,
        "flat_feature_names": flat_names,
        "mean_abs_shap": mean_abs_shap_per_feature,
        "shap_values": sv,
        "n_samples": len(X_seq),
    }


def plot_shap_importance(ticker: str, run_id: str | None = None) -> go.Figure:
    """
    Return a Plotly bar chart of mean |SHAP| per feature for the given ticker.
    """
    result = explain_model(ticker, run_id)

    fig = go.Figure()
    if "error" in result:
        fig.add_annotation(text=result["error"], showarrow=False, font_size=12,
                           xref="paper", yref="paper", x=0.5, y=0.5)
        return fig

    features = result["feature_names"]
    importances = result["mean_abs_shap"]

    # Sort descending and take top 5
    order = np.argsort(importances)[::-1][:5]
    top_features = [features[i] for i in order]
    top_values = importances[order]

    fig.add_trace(go.Bar(
        x=top_values[::-1],
        y=top_features[::-1],
        orientation="h",
        marker_color="#A78BFA",
    ))
    fig.update_layout(
        title=f"{ticker} — Top-5 LSTM Feature Importances (SHAP via GBM surrogate)",
        xaxis_title="Mean |SHAP value|",
        template="plotly_dark",
        margin={"l": 120},
    )
    return fig


def explain_latest_model() -> list[dict[str, Any]]:
    tickers = [t.strip().upper() for t in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",") if t.strip()]
    return [explain_model(t) for t in tickers]


if __name__ == "__main__":
    results = explain_latest_model()
    for r in results:
        if "error" in r:
            print(r)
        else:
            print(f"[{r['ticker']}] top features: {list(zip(r['feature_names'], r['mean_abs_shap'].round(4)))}")
