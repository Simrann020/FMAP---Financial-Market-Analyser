"""MLflow model logging that tolerates Python builds without stdlib lzma (_lzma)."""

from __future__ import annotations

import os
import tempfile


def _lzma_related(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "lzma" in msg or "_lzma" in msg


def _chain_has_lzma_issue(exc: BaseException) -> bool:
    cur: BaseException | None = exc
    while cur is not None:
        if _lzma_related(cur):
            return True
        cur = cur.__cause__ or cur.__context__
    return False


def log_pytorch_model(model, name: str, registered_model_name: str | None = None) -> None:
    import mlflow.pytorch
    import torch

    kwargs: dict = {}
    if registered_model_name:
        kwargs["registered_model_name"] = registered_model_name

    try:
        try:
            mlflow.pytorch.log_model(model, name=name, **kwargs)
        except TypeError:
            mlflow.pytorch.log_model(model, artifact_path=name, **kwargs)
    except BaseException as e:
        if not _chain_has_lzma_issue(e):
            raise
        fd, path = tempfile.mkstemp(suffix=".pt")
        os.close(fd)
        try:
            torch.save(model.cpu(), path)
            mlflow.log_artifact(path, artifact_path=name)
        finally:
            os.unlink(path)
        print(
            "Note: mlflow.pytorch.log_model failed (lzma/_lzma missing). Logged full model via torch.save instead. "
            "For standard MLflow PyFunc models, rebuild Python with xz: brew install xz && pyenv uninstall 3.10.13 && pyenv install 3.10.13"
        )
        return


def log_sklearn_model(model, name: str, registered_model_name: str | None = None) -> None:
    import joblib
    import mlflow.sklearn

    kwargs: dict = {}
    if registered_model_name:
        kwargs["registered_model_name"] = registered_model_name

    try:
        try:
            mlflow.sklearn.log_model(model, name=name, **kwargs)
        except TypeError:
            mlflow.sklearn.log_model(model, artifact_path=name, **kwargs)
    except BaseException as e:
        if not _chain_has_lzma_issue(e):
            raise
        fd, path = tempfile.mkstemp(suffix=".joblib")
        os.close(fd)
        try:
            joblib.dump(model, path)
            mlflow.log_artifact(path, artifact_path=name)
        finally:
            os.unlink(path)
        print(
            "Note: mlflow.sklearn.log_model failed (lzma/_lzma missing). Logged joblib artifact instead. "
            "Rebuild Python with xz for full MLflow PyFunc support."
        )
        return
