"""Static checks of the Kestra flows: they are definitions, the demonstration does not run them."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
FLOWS = sorted((ROOT / "orchestration/kestra").glob("*.yaml"))
SQL = "".join(path.read_text() for path in (ROOT / "sql").glob("*.sql"))


def tasks(flow: dict) -> list[dict]:
    return flow["tasks"]


@pytest.mark.parametrize("path", FLOWS, ids=lambda path: path.stem)
def test_flow_is_complete_and_holds_no_credential(path):
    text = path.read_text()
    flow = yaml.safe_load(text)
    assert flow["id"] == path.stem
    assert flow["namespace"] == "linky"
    assert flow["tasks"] and flow["triggers"]
    for value in re.findall(r"(?:password|username|server|url|PG\w+|MLFLOW\w+): *(.+)", text):
        assert re.fullmatch(r"\"\{\{ kv\('\w+'\) \}\}\"", value), value


@pytest.mark.parametrize("path", FLOWS, ids=lambda path: path.stem)
def test_flow_calls_something_that_exists(path):
    for task in tasks(yaml.safe_load(path.read_text())):
        if "sql" in task:
            procedure = re.match(r"CALL ([\w.]+)\(", task["sql"]).group(1)
            assert f"CREATE PROCEDURE {procedure}(" in SQL
        else:
            assert task["commands"] in (["linky train"], ["linky forecast"])


def test_forecast_runs_after_the_hourly_refresh():
    minute = {
        p.stem: int(yaml.safe_load(p.read_text())["triggers"][0].get("cron", "0").split()[0]) for p in FLOWS
    }
    assert minute["linky_hourly"] < minute["linky_train"] < minute["linky_forecast"]
