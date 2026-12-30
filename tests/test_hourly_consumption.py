"""The SQL that turns cumulative meter indexes into hourly consumption, on hand-computed cases."""

import pytest


def send(conn, *readings):
    """Record (time on 2026-05-04, tier, index) readings, in the order given."""
    for clock, tier, value in readings:
        conn.execute(
            "CALL raw.record_reading(%s, %s, %s)",
            (f"tier_{tier}_summation_delivered", value, f"2026-05-04 {clock}+00"),
        )


def refresh(conn, clock):
    conn.execute("CALL gold.refresh_hourly_consumption(%s)", (f"2026-05-04 {clock}+00",))


def consumption(conn) -> dict:
    """{(hour of the day, tier): kWh}"""
    rows = conn.execute("SELECT hour, tier, consumption_kwh FROM gold.hourly_consumption").fetchall()
    return {(hour.hour, tier): kwh for hour, tier, kwh in rows}


def test_consumption_is_the_difference_between_the_last_indexes_of_two_hours(conn):
    send(conn, ("08:59", 2, 100.0), ("09:10", 2, 100.2), ("09:58", 2, 100.7), ("10:59", 2, 102.0))
    refresh(conn, "11:00")
    assert consumption(conn) == pytest.approx({(8, 2): 0.0, (9, 2): 0.7, (10, 2): 1.3})


def test_each_tariff_has_its_own_index(conn):
    """Off-peak ends at 06:00: tier 1 stops, tier 2 resumes from its index of the evening before."""
    send(conn, ("04:59", 1, 50.0), ("04:59", 2, 900.0), ("05:59", 1, 50.4), ("06:59", 2, 900.9))
    refresh(conn, "07:00")
    assert consumption(conn) == pytest.approx({(4, 1): 0, (4, 2): 0, (5, 1): 0.4, (6, 2): 0.9})


def test_after_an_outage_the_first_index_of_each_tariff_is_unreliable(conn):
    """Silence from 04:00 to 06:59, across the change of tariff at 06:00."""
    send(conn, ("01:59", 2, 900.0), ("02:59", 1, 50.0), ("03:59", 1, 50.5))
    send(conn, ("07:59", 2, 903.0), ("08:59", 2, 903.4), ("09:59", 1, 52.0), ("10:59", 1, 52.1))
    refresh(conn, "11:00")
    assert consumption(conn) == pytest.approx(
        {(1, 2): 0, (2, 1): 0, (3, 1): 0.5, (7, 2): 3.0, (8, 2): 0.4, (9, 1): 1.5, (10, 1): 0.1}
    )
    rows = conn.execute("SELECT hour FROM gold.hourly_consumption WHERE reliable ORDER BY hour").fetchall()
    assert [hour.hour for (hour,) in rows] == [3, 8, 10]


def test_an_index_that_goes_backwards_counts_as_zero(conn):
    send(conn, ("08:59", 2, 100.0), ("09:59", 2, 99.96), ("10:59", 2, 100.46))
    refresh(conn, "11:00")
    assert consumption(conn) == pytest.approx({(8, 2): 0.0, (9, 2): 0.0, (10, 2): 0.5})


def test_the_unfinished_hour_is_left_out_then_added_in_full(conn):
    send(conn, ("08:59", 2, 100.0), ("09:04", 2, 100.1))
    refresh(conn, "09:05")
    assert set(consumption(conn)) == {(8, 2)}
    send(conn, ("09:59", 2, 101.2))
    refresh(conn, "10:05")
    assert consumption(conn)[9, 2] == pytest.approx(1.2)


def test_a_refresh_catches_up_after_missed_runs(conn):
    send(conn, ("00:59", 2, 10.0))
    refresh(conn, "01:05")
    send(conn, *((f"{hour:02}:59", 2, 10.0 + hour) for hour in range(1, 12)))
    refresh(conn, "12:05")
    assert consumption(conn) == pytest.approx({(0, 2): 0.0} | {(hour, 2): 1.0 for hour in range(1, 12)})


def test_a_late_message_does_not_replace_a_newer_index(conn):
    send(conn, ("08:59", 2, 100.0), ("09:50", 2, 100.8), ("09:20", 2, 100.3))
    refresh(conn, "10:00")
    assert consumption(conn)[9, 2] == pytest.approx(0.8)


def test_other_metrics_are_only_stored_raw(conn):
    conn.execute("CALL raw.record_reading('apparent_power', 420)")
    assert conn.execute("SELECT count(*) FROM raw.linky").fetchone() == (1,)
    assert conn.execute("SELECT count(*) FROM silver.meter_index").fetchone() == (0,)
