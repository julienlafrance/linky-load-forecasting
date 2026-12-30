"""Command line entry point. The database is set by the standard PG* variables of libpq."""

import argparse

import pandas as pd
import psycopg

from . import backtest, demo, pipeline
from .series import load_hourly


def _utc_hour(text: str) -> pd.Timestamp:
    stamp = pd.Timestamp.now("UTC") if text == "now" else pd.Timestamp(text)
    stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
    return stamp.floor("h")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="linky", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in {
        "refresh": "compute hourly consumption from the meter indexes",
        "train": "select and fit the model on the last 21 days",
        "forecast": "score past forecasts and forecast the next 72 hours",
        "demo": "seed an empty database with a synthetic household and run every step on it",
    }.items():
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "--as-of", type=_utc_hour, default="now", help="reference time (default: now, UTC)"
        )
    command = commands.add_parser("backtest", help="replay the schedule on past data, against references")
    command.add_argument("--csv", help="read `hour,consumption_kwh` from a file instead of the database")
    command.add_argument("--first", type=_utc_hour, help="first issue time (default: after 21 days of data)")
    command.add_argument("--last", type=_utc_hour, help="last issue time (default: 72 hours before the end)")
    return parser


def _backtest(args) -> None:
    if args.csv:
        load = backtest.read_csv(args.csv)
    else:
        with psycopg.connect() as conn:
            load = load_hourly(conn, pd.Timestamp("2000-01-01", tz="UTC"), _utc_hour("now"))
    first, last = backtest.default_range(load)
    first, last = args.first or first, args.last or last
    errors, runs = backtest.run(load, first, last)
    count = f"{runs} forecast{'s' if runs > 1 else ''}"
    print(f"{count} issued from {first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} UTC")
    print(errors.astype({"pairs": int}).round(3).to_string(na_rep="-"))


def main() -> None:
    args = _parser().parse_args()
    if args.command == "backtest":
        try:
            return _backtest(args)
        except ValueError as error:
            raise SystemExit(f"linky backtest: {error}") from None
    with psycopg.connect() as conn:
        if args.command == "refresh":
            conn.execute("CALL gold.refresh_hourly_consumption(%s)", (args.as_of,))
        elif args.command == "train":
            pipeline.run_training(conn, args.as_of)
        elif args.command == "forecast":
            pipeline.run_forecast(conn, args.as_of)
        elif args.command == "demo":
            demo.run(conn, args.as_of)


if __name__ == "__main__":
    main()
