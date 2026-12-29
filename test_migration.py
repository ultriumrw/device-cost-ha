"""Exercise the migration separately from the Home Assistant runtime."""

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock


def test_single_aircon():
    tree = ast.parse(
        (
            Path(__file__).parent / "custom_components/device_cost/__init__.py"
        ).read_text()
    )
    tree.body = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)]
    registry = Mock()
    namespace = {"DOMAIN": "device_cost", "er": registry}
    exec(compile(tree, "migration", "exec"), namespace)
    service = NS(
        subentry_id="ledger",
        title="Aircon",
        data={"source": "sensor.aircon", "price": 0.24},
    )
    entry = NS(entry_id="old", version=2, subentries={"ledger": service})
    manager = Mock()
    manager.async_update_entry.side_effect = lambda obj, **kw: vars(obj).update(kw)
    manager.async_remove_subentry.side_effect = lambda obj, key: obj.subentries.pop(key)
    registry.async_entries_for_config_entry.return_value = [
        NS(platform="device_cost", config_subentry_id="ledger", entity_id=key)
        for key in ("today", "week", "month", "total")
    ]
    assert asyncio.run(
        namespace["async_migrate_entry"](NS(config_entries=manager), entry)
    )
    assert not entry.subentries and entry.title == "Aircon" and entry.version == 3
    assert entry.data["legacy_id"] == "ledger" and entry.data["price"] == 0.24
    assert entry.unique_id == "sensor.aircon"
    assert registry.async_get.return_value.async_update_entity.call_count == 4
