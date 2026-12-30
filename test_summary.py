"""Test summary lifecycle with a local coordinator adapter."""

import ast
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

from ledger import combined, snapshot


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
        "combined": combined,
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
        "a": ("GBP", snapshot({"month": 2}, now)),
        "b": ("EUR", snapshot({"month": 9}, now)),
    }
    entities = []
    namespace["setup_summaries"](
        NS(data={"device_cost": rows}), Mock(), entities.extend
    )
    update = connect.call_args.args[-1]
    sensors = {s._attr_native_unit_of_measurement: s for s in entities}
    assert sensors["GBP"].native_value == 2 and sensors["EUR"].native_value == 9
    rows["c"] = ("GBP", snapshot({"month": 3}, now))
    update("GBP")
    assert sensors["GBP"].native_value == 5
    assert sensors["GBP"].extra_state_attributes["appliance_count"] == 2
    del rows["b"]
    update("EUR")
    assert not sensors["EUR"].available
    assert len(entities) == 2
