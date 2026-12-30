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
