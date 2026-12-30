"""A disposable PostgreSQL with the repository's schema, for the tests that need SQL."""

import shutil
import subprocess
import time
from pathlib import Path

import psycopg
import pytest

SQL_FILES = sorted((Path(__file__).parents[1] / "sql").glob("*.sql"))
IMAGE = "postgres:16-alpine"


def _docker(*args: str) -> str:
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(scope="session")
def server():
    """Connection string of a PostgreSQL container that lives as long as the test session."""
    if shutil.which("docker") is None:
        pytest.skip("the SQL and API tests need Docker")
    options = ["-e", "POSTGRES_PASSWORD=test", "-p", "127.0.0.1::5432"]
    container = _docker("run", "--detach", "--rm", *options, IMAGE)
    try:
        port = _docker("port", container, "5432/tcp").rsplit(":", 1)[1]
        dsn = f"host=127.0.0.1 port={port} user=postgres password=test"
        for _ in range(60):
            try:
                psycopg.connect(dsn).close()
                break
            except psycopg.OperationalError:
                time.sleep(0.5)
        yield dsn
    finally:
        _docker("rm", "--force", "--volumes", container)


@pytest.fixture
def database(server, monkeypatch) -> str:
    """A new database with the schema; the PG* variables point to it."""
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS linky_test WITH (FORCE)")
        admin.execute("CREATE DATABASE linky_test")
    dsn = f"{server} dbname=linky_test"
    with psycopg.connect(dsn) as conn:
        for path in SQL_FILES:
            conn.execute(path.read_text())
    for name, value in psycopg.conninfo.conninfo_to_dict(dsn).items():
        monkeypatch.setenv({"dbname": "PGDATABASE"}.get(name, f"PG{name.upper()}"), str(value))
    return dsn


@pytest.fixture
def conn(database):
    with psycopg.connect(database, options="-c timezone=UTC") as connection:
        yield connection
