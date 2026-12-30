from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from ledger import Ledger, combined, snapshot

t = datetime(2025, 12, 31, 23, tzinfo=UTC)


def test_power():
    meter = Ledger({}, True, 5)
    meter.update(t, 2, 0.25)
    meter.update(t + timedelta(minutes=30), 2, -0.1)
    meter.update(t + timedelta(hours=2), 0, 0.4)
    assert abs(meter.book["yesterday"] - 0.15) < 1e-9
    assert meter.book["year"] == meter.book["month"] == meter.book["today"] == -0.2
    assert abs(meter.book["cycle"] + 0.05) < 1e-9


def test_meter():
    meter = Ledger({}, False, 0)
    for i, (value, rate) in enumerate(
        [(50, 0.2), (51, 0.5), (0, 0.5), (2, None), (6, 0.3)]
    ):
        meter.update(t + timedelta(minutes=i), value, rate)
    assert meter.book["total"] == 1.2
    Ledger(meter.book, False, 0).update(t + timedelta(days=3), 100, 0.3)
    assert meter.book["total"] == 1.2
    assert meter.book["yesterday"] is None


def test_dst():
    start = datetime(2026, 3, 29, tzinfo=ZoneInfo("Europe/London"))
    meter = Ledger({}, True, 5)
    meter.update(start, 1, 1)
    meter.update(start + timedelta(days=1), 0, 1)
    assert meter.book["yesterday"] == 23


def test_calendar_costs():
    start = datetime(2026, 1, 31, 23, tzinfo=UTC)
    meter = Ledger({}, True, 5)
    meter.update(start, 1, 0.25)
    meter.update(start + timedelta(hours=2), 1, 0.25)
    assert meter.book["today"] == meter.book["month"] == 0.25
    assert meter.book["week"] == 0.50
    meter.update(start + timedelta(hours=26), 0, 0.25)
    assert meter.book["week"] == meter.book["today"] == 0.25
    assert meter.book["month"] == 6.25
    assert meter.book["total"] == 6.50


def test_previous_periods_and_comparison():
    start = datetime(2026, 5, 31, 22, tzinfo=UTC)
    meter = Ledger({}, True, 5)
    meter.update(start, 1, 0.25)
    end = start + timedelta(hours=3)
    meter.update(end, 0, 0.25)
    row = snapshot(meter.book, end)
    assert row["last_month"] == row["last_week"] == row["yesterday"] == 0.50
    assert (
        row["today_difference"]
        == row["month_difference"]
        == row["week_difference"]
        == -0.25
    )
    assert row["projected_month"] is None


def test_forecast_restart_and_negative_price():
    start = datetime(2028, 2, 1, tzinfo=UTC)
    meter = Ledger({}, True, 5)
    meter.update(start, 1, -0.25)
    meter.update(start + timedelta(hours=23), 1, -0.25)
    assert snapshot(meter.book, start + timedelta(hours=23))["projected_month"] is None
    end = start + timedelta(days=1)
    meter.update(end, 1, 0.25)
    restored = Ledger(dict(meter.book), True, 5)
    restored.update(end, 1, 0.25)
    assert snapshot(restored.book, end)["projected_month"] == -29 * 6


def test_combined_unknown_and_missing_history():
    now = datetime(2026, 1, 2, tzinfo=UTC)
    first = snapshot(
        {"month": 3, "last_month": 2, "sample_cost": 3, "sample_seconds": 86400}, now
    )
    second = snapshot({"month": 1}, now)
    both = combined([first, second])
    assert both["month"] == 4
    assert (
        both["projected_month"]
        is both["last_month"]
        is both["month_difference"]
        is None
    )
    assert combined([first, first])["projected_month"] == 186
    assert combined([])["month"] is None


def test_dst_forecast_and_skipped_periods():
    start = datetime(2026, 3, 1, tzinfo=ZoneInfo("Europe/London"))
    meter = Ledger({}, True, 5)
    meter.update(start, 1, 1)
    end = start + timedelta(days=1)
    meter.update(end, 1, 1)
    assert snapshot(meter.book, end)["projected_month"] == 31 * 24 - 1
    meter = Ledger(meter.book, True, 5)
    meter.update(start + timedelta(days=80), 1, 1)
    assert meter.book["last_week"] is meter.book["last_month"] is None


def test_daily_history_retention_and_skipped_days():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    meter = Ledger({}, True, 5)
    meter.update(start, 1, 0.25)
    meter.update(start + timedelta(days=32), 0, 0.25)
    assert len(meter.book["daily_history"]) == 29
    assert meter.book["daily_history"]["2026-02-01"] == 6
    restored = Ledger(dict(meter.book), True, 5)
    restored.update(start + timedelta(days=35), 0, 0)
    assert "2026-02-04" not in restored.book["daily_history"]
