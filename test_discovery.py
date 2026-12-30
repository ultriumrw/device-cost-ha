"""Discovery and form tests using a minimal Home Assistant adapter."""

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).parent / "custom_components/device_cost"


def state(name, unit="W"):
    return NS(
        entity_id="sensor." + name,
        name=name,
        state="0",
        attributes={"unit_of_measurement": unit},
    )


class Flow:
    def __init_subclass__(cls, **kw):
        pass

    def __init__(self, hass):
        self.hass = hass
        self.context = {}

    async def async_set_unique_id(self, source, **kwargs):
        self.context["unique_id"] = source

    def _abort_if_unique_id_configured(self):
        pass

    def _async_current_entries(self):
        return []

    def async_show_form(self, **kw):
        return kw

    def add_suggested_values_to_schema(self, schema, values):
        return schema

    def async_create_entry(self, **kw):
        return kw["data"]

    def async_abort(self, reason):
        return reason


@pytest.fixture
def setup():
    states = {
        s.entity_id: s
        for s in [
            state("a"),
            state("b"),
            state("ignored"),
            state("configured"),
            state("energy", "Wh"),
            state("kw", "kW"),
        ]
    }
    entries = [
        NS(unique_id="sensor." + key, data={}, subentries={})
        for key in ("ignored", "configured")
    ]
    pending = []
    added = []

    async def init(domain, context, data):
        if context["source"] == "discover":
            pending.append({"context": {"unique_id": data["source"]}})
        else:
            added.append(await ns["DeviceCostFlow"](hass).async_step_import(data))

    manager = NS(
        async_entries=lambda domain, include_ignore: entries,
        flow=NS(async_init=init, async_progress_by_handler=lambda domain: pending),
    )
    hass = NS(
        config_entries=manager,
        config=NS(currency="GBP"),
        services=Mock(),
        bus=Mock(),
        async_create_task=asyncio.create_task,
        states=NS(get=states.get, async_all=lambda domain: states.values()),
    )
    ns = {
        "DOMAIN": "device_cost",
        "callback": lambda f: f,
        "EVENT_STATE_CHANGED": "changed",
        "async_at_start": lambda h, f: f(h),
        "config_entries": NS(
            ConfigFlow=Flow,
            SOURCE_INTEGRATION_DISCOVERY="discover",
            SOURCE_IMPORT="import",
        ),
        "SelectSelectorConfig": dict,
        "EntitySelectorConfig": dict,
        "SelectSelector": lambda config: list,
        "EntitySelector": lambda config: str,
    }
    for name in ("discovery.py", "config_flow.py"):
        tree = ast.parse((ROOT / name).read_text())
        tree.body = [n for n in tree.body if not isinstance(n, ast.ImportFrom)]
        exec(compile(tree, name, "exec"), ns)  # noqa: S102 - local integration source only
    return ns, hass, pending, added


def test_start_rescan_and_new_sensor(setup):
    ns, hass, pending, added = setup

    async def run():
        ns["register"](hass)
        await asyncio.sleep(0)
        await hass.services.async_register.call_args.args[2](None)
        assert len(pending) == 2
        new = state("new")
        hass.states.get.__self__[new.entity_id] = new
        hass.bus.async_listen.call_args.args[1](
            NS(data={"entity_id": new.entity_id, "new_state": new})
        )
        await asyncio.sleep(0)
        assert len(pending) == 3 and not added

    asyncio.run(run())


def test_confirm_and_batch(setup):
    ns, hass, _pending, added = setup
    flow = ns["DeviceCostFlow"](hass)
    form = asyncio.run(flow.async_step_integration_discovery({"source": "sensor.a"}))
    assert form["step_id"] == "confirm" and not added
    data = form["data_schema"]({"price": 0.25})
    assert asyncio.run(flow.async_step_confirm(data))["source"] == "sensor.a"
    flow = ns["DeviceCostFlow"](hass)
    form = asyncio.run(flow.async_step_user())
    data = form["data_schema"](
        {"sources": ["sensor.a", "sensor.b"], "tariff": "sensor.price"}
    )
    result = asyncio.run(flow.async_step_user(data))
    assert result["name"] == "a" and added[0]["name"] == "b"
    assert result["tariff"] == added[0]["tariff"] == "sensor.price"


def test_ignore_and_validation(setup):
    ns, hass, _pending, added = setup
    assert set(ns["candidates"](hass)) == {"sensor.a", "sensor.b"}
    flow = ns["DeviceCostFlow"](hass)
    assert asyncio.run(
        flow.async_step_user({"sources": ["sensor.a"], "currency": "GBP"})
    )["errors"] == {"base": "price"}
    assert not added
