from datetime import datetime, timedelta, UTC
from zoneinfo import ZoneInfo
from ledger import Ledger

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
    assert meter.book["yesterday"] == 0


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
