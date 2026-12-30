"""Test summary lifecycle with a local coordinator adapter."""

import ast
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

from ledger import snapshot, summary


def test_summary_currency_and_lifecycle():
    class Coordinator:
        def __init__(self, *args, **kwargs):
            pass

        def async_set_updated_data(self, data):
            self.data = data

    class Entity:
        available = True

        def __init__(self, coordinator):
            self.coordinator = coordinator

    connect = Mock()
    namespace = {
        "DataUpdateCoordinator": Coordinator,
        "CoordinatorEntity": Entity,
        "SensorEntity": object,
        "SensorDeviceClass": Mock(),
        "logging": Mock(),
        "callback": lambda fn: fn,
        "async_dispatcher_connect": connect,
        "UPDATED": "update",
        "DOMAIN": "device_cost",
        "summary": summary,
        "BUDGETS": "budgets",
    }
    path = Path(__file__).parent / "custom_components/device_cost/sensor.py"
    tree = ast.parse(path.read_text())
    tree.body = [
        node
        for node in tree.body
        if getattr(node, "name", "") in {"rounded", "setup_summaries", "SummarySensor"}
    ]
    exec(compile(tree, str(path), "exec"), namespace)  # noqa: S102
    now = datetime(2026, 1, 2, tzinfo=UTC)
    rows = {
        "a": ("GBP", dict(snapshot({"month": 2}, now), name="A", source="a")),
        "b": ("EUR", dict(snapshot({"month": 9}, now), name="B", source="b")),
    }
    entities = []
    namespace["setup_summaries"](
        NS(data={"device_cost": rows}), Mock(), entities.extend
    )
    update = connect.call_args.args[-1]
    sensors = {s._attr_native_unit_of_measurement: s for s in entities}
    assert sensors["GBP"].native_value == 2 and sensors["EUR"].native_value == 9
    rows["c"] = ("GBP", dict(snapshot({"month": 3}, now), name="C", source="c"))
    update("GBP")
    assert sensors["GBP"].native_value == 5
    assert sensors["GBP"].extra_state_attributes["appliance_count"] == 2
    del rows["b"]
    update("EUR")
    assert not sensors["EUR"].available
    assert len(entities) == 2


def test_top_five_budget_and_rates():
    now = datetime(2026, 11, 1, tzinfo=UTC)
    rows = [
        dict(
            snapshot({"month": cost}, now),
            name=name,
            source="sensor." + name,
            hourly=0.25,
            rate=0.20,
        )
        for name, cost in zip("fbaced", [10, 20, 20, 5, 25, -5], strict=True)
    ]
    result = summary(rows, 60)
    assert [item["name"] for item in result["top_five"]] == list("eabfc")
    assert result["month"] == 75 and result["budget_remaining"] == -15
    assert result["budget_percent"] == 125
    assert result["hourly"] == 1.5 and result["rate"] == 0.2
    rows[0].update(rate=-0.2, hourly=None)
    result = summary(rows, 0)
    assert result["hourly"] is result["rate"] is result["monthly_budget"] is None
    assert result["budget_percent"] is result["budget_remaining"] is None


def test_excluded_cost_and_unavailable_input():
    from ledger import input_health

    now = datetime(2026, 12, 30, tzinfo=UTC)
    a = dict(
        snapshot({"month": 5}, now),
        name="Plug",
        source="a",
        date="2026-12-30",
        history={"2026-12-30": 1},
        health=input_health(None, 0.2),
    )
    b = dict(a, source="b", month=90, exclude=True)
    result = summary([a, b], 10)
    assert result["appliance_count"] == 1 and result["budget_remaining"] == 5
    assert result["issues"] == [
        {"name": "Plug", "source": "a", "status": "source_unavailable"}
    ]
    assert (
        len(result["daily_history"]) == 30 and result["daily_history"][-1]["cost"] == 1
    )
    assert result["daily_history"][0]["cost"] is None
    assert summary([b], 10)["month"] is None
    assert input_health(0, -1) == "ok" and input_health(0, None) == "tariff_unavailable"


def test_budget_notifications_restart_and_month():
    from ledger import alert_level

    assert alert_level({}, "2026-12", 100, 74.99) is None
    first = alert_level({}, "2026-12", 100, 75)
    assert first["level"] == 75
    assert alert_level(dict(first), "2026-12", 100, 80) is None
    second = alert_level(first, "2026-12", 100, 90)
    assert second["level"] == 90
    third = alert_level(second, "2026-12", 100, 102)
    assert third["level"] == 100
    assert alert_level(third, "2026-12", 100, 90) is None
    assert alert_level(third, "2027-01", 100, 79)["level"] == 75
    assert alert_level({}, "2026-12", 0, 25) is None
