"""Model registry: each training run is an MLflow run, each trained model a registered version."""

import json

import mlflow
import pandas as pd

from .model import FittedModel

EXPERIMENT = "linky-sarima"
MODEL_FILE = "model.json"


def save(model: FittedModel, aic: dict[str, float], trained_at: pd.Timestamp) -> str:
    """Log a training run and return its id."""
    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"train-{trained_at:%Y%m%dT%H}") as run:
        mlflow.set_tag("phase", "train")
        mlflow.log_params({"model": model.label, "trained_at": trained_at.isoformat()})
        mlflow.log_dict({"candidates_aic": aic}, "selection.json")
        mlflow.log_dict(
            {"order": model.order, "seasonal_order": model.seasonal_order, "params": model.params},
            MODEL_FILE,
        )
        return run.info.run_id


def load_latest(as_of: pd.Timestamp) -> FittedModel:
    """The model with the latest reference time that is not after `as_of`."""
    runs = mlflow.search_runs(
        experiment_names=[EXPERIMENT],
        filter_string="tags.phase = 'train' and attributes.status = 'FINISHED'",
        order_by=["attributes.start_time DESC"],
        output_format="list",
    )
    trained_at = {run.info.run_id: pd.Timestamp(run.data.params["trained_at"]) for run in runs}
    usable = [run_id for run_id, trained in trained_at.items() if trained <= as_of]
    if not usable:
        raise LookupError(f"no model trained by {as_of:%Y-%m-%d %H:%M} UTC: run `linky train` first")
    latest = max(usable, key=trained_at.get)
    stored = json.loads(mlflow.artifacts.load_text(f"runs:/{latest}/{MODEL_FILE}"))
    return FittedModel(tuple(stored["order"]), tuple(stored["seasonal_order"]), tuple(stored["params"]))
