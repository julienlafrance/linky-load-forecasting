"""Command line entry point. The database is set by the standard PG* variables of libpq."""

import argparse

import pandas as pd
import psycopg

from . import pipeline


def _utc_hour(text: str) -> pd.Timestamp:
    stamp = pd.Timestamp.now("UTC") if text == "now" else pd.Timestamp(text)
    stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
    return stamp.floor("h")


def main() -> None:
    parser = argparse.ArgumentParser(prog="linky", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in {
        "refresh": "compute hourly consumption from the meter indexes",
        "train": "select and fit the model on the last 21 days",
        "forecast": "score past forecasts and forecast the next 72 hours",
    }.items():
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "--as-of", type=_utc_hour, default="now", help="reference time (default: now, UTC)"
        )
    args = parser.parse_args()

    with psycopg.connect(options="-c timezone=UTC") as conn:
        if args.command == "refresh":
            conn.execute("CALL gold.refresh_hourly_consumption(%s)", (args.as_of,))
        elif args.command == "train":
            pipeline.run_training(conn, args.as_of)
        elif args.command == "forecast":
            pipeline.run_forecast(conn, args.as_of)


if __name__ == "__main__":
    main()
