"""Model registry: each training run is an MLflow run, each trained model a registered version."""

import json

import mlflow

from .model import FittedModel

EXPERIMENT = "linky-sarima"
MODEL_FILE = "model.json"


def save(model: FittedModel, aic: dict[str, float], trained_at) -> str:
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


def load_latest() -> FittedModel:
    """The model of the most recent training run."""
    runs = mlflow.search_runs(
        experiment_names=[EXPERIMENT],
        filter_string="tags.phase = 'train' and attributes.status = 'FINISHED'",
        order_by=["attributes.start_time DESC"],
        max_results=1,
        output_format="list",
    )
    if not runs:
        raise LookupError("no trained model: run `linky train` first")
    stored = json.loads(mlflow.artifacts.load_text(f"runs:/{runs[0].info.run_id}/{MODEL_FILE}"))
    return FittedModel(tuple(stored["order"]), tuple(stored["seasonal_order"]), tuple(stored["params"]))
