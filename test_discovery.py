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
        self.config_entry = NS(data={})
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
        data={"budgets": {}},
        config_entries=manager,
        config=NS(currency="GBP"),
        services=Mock(),
        bus=Mock(),
        async_create_task=asyncio.create_task,
        states=NS(get=states.get, async_all=lambda domain: states.values()),
    )
    from unittest.mock import AsyncMock

    store = NS(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
    ns = {
        "DOMAIN": "device_cost",
        "BUDGETS": "budgets",
        "UPDATED": "updated",
        "async_dispatcher_send": Mock(),
        "SETTINGS_ID": "shared_tariff_settings",
        "Store": lambda *args: store,
        "callback": lambda f: f,
        "EVENT_STATE_CHANGED": "changed",
        "async_at_start": lambda h, f: f(h),
        "config_entries": NS(
            ConfigFlow=Flow,
            OptionsFlow=Flow,
            ConfigEntryState=NS(LOADED="loaded"),
            SOURCE_INTEGRATION_DISCOVERY="discover",
            SOURCE_IMPORT="import",
        ),
        "SelectSelectorConfig": dict,
        "EntitySelectorConfig": dict,
        "SelectSelector": lambda config: list,
        "EntitySelector": lambda config: str,
    }
    for name in ("naming.py", "discovery.py", "config_flow.py"):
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


def test_global_tariff_and_fixed_override(setup):
    ns, hass, _, added = setup
    store = ns["tariff_store"](hass)
    store.async_load.return_value = {"tariff": "sensor.live", "minor": True}
    flow = ns["DeviceCostFlow"](hass)
    flow.add_suggested_values_to_schema = Mock(
        side_effect=lambda schema, values: schema
    )
    form = asyncio.run(flow.async_step_user())
    assert flow.add_suggested_values_to_schema.call_args.args[1] == {
        "tariff": "sensor.live"
    }
    data = form["data_schema"](
        {"sources": ["sensor.a", "sensor.b"], "tariff": "sensor.live"}
    )
    item = asyncio.run(flow.async_step_user(data))
    assert item["minor"] and item["shared_tariff"] and added[0]["shared_tariff"]
    data = form["data_schema"]({"sources": ["sensor.a"], "price": 25})
    assert "shared_tariff" not in asyncio.run(flow.async_step_user(data))


def test_options_protect_existing_prices(setup):
    from unittest.mock import AsyncMock

    ns, hass, pending, _ = setup
    pending.extend(
        [
            {"context": {"source": "discover"}, "flow_id": "waiting"},
            {"context": {"source": "user"}, "flow_id": "manual"},
        ]
    )
    hass.config_entries.flow.async_configure = AsyncMock()
    manager = hass.config_entries
    entries = manager.async_entries("device_cost", True)
    entries[0].data = {"source": "sensor.a", "price": 0.3}
    entries[1].data = {
        "source": "sensor.b",
        "shared_tariff": True,
        "tariff": "sensor.old",
    }
    for index, entry in enumerate(entries):
        entry.state = "loaded"
        entry.entry_id = str(index)
    manager.async_update_entry = lambda entry, data: setattr(entry, "data", data)
    manager.async_schedule_reload = Mock()
    flow = ns["TariffOptions"](hass)
    values = {"tariff": "sensor.new", "minor": False, "apply_all": False}
    asyncio.run(flow.async_step_init(values))
    assert entries[0].data["price"] == 0.3
    assert entries[1].data["tariff"] == "sensor.new"
    manager.async_schedule_reload.assert_called_once_with("1")
    manager.flow.async_configure.assert_awaited_once_with("waiting", None)
    asyncio.run(flow.async_step_init(dict(values, apply_all=True)))
    assert entries[0].data["tariff"] == "sensor.new" and "price" not in entries[0].data
    asyncio.run(flow.async_step_init({"minor": False, "apply_all": False}))
    assert (
        "shared_tariff" not in entries[0].data
        and entries[0].data["tariff"] == "sensor.new"
    )


def test_shared_settings_row(setup):
    ns, hass, _, added = setup
    flow = ns["DeviceCostFlow"](hass)
    flow.async_create_entry = Mock()
    asyncio.run(flow.async_step_import({"settings_only": True}))
    assert flow.context["unique_id"] == "shared_tariff_settings"
    flow.async_create_entry.assert_called_once_with(
        title="All appliances · Settings & summary", data={"settings_only": True}
    )
    assert not added


def test_currency_budget_change_and_disable(setup):
    ns, hass, _, _ = setup
    flow = ns["TariffOptions"](hass)
    hass.data["budgets"]["EUR"] = 100
    asyncio.run(flow.async_step_init({"budget": 75, "minor": False}))
    assert hass.data["budgets"] == {"GBP": 75, "EUR": 100}
    ns["async_dispatcher_send"].assert_called_once_with(hass, "updated", "GBP")
    asyncio.run(flow.async_step_init({"budget": 0, "minor": False}))
    assert hass.data["budgets"] == {"EUR": 100}


def test_reconfigure_keeps_ledger_and_edits_tariff(setup):
    ns, hass, _, _ = setup
    flow = ns["DeviceCostFlow"](hass)
    entry = NS(
        title="Fan",
        data={
            "source": "sensor.a",
            "legacy_id": "saved",
            "price": 0.25,
            "currency": "GBP",
            "threshold": 5,
        },
    )
    flow._get_reconfigure_entry = lambda: entry
    flow.async_update_reload_and_abort = lambda e, **kwargs: kwargs
    form = asyncio.run(flow.async_step_reconfigure())
    values = form["data_schema"](
        {"name": "Fan", "tariff": "sensor.live", "exclude": True, "threshold": 3}
    )
    result = asyncio.run(flow.async_step_reconfigure(values))["data"]
    assert result["legacy_id"] == "saved" and result["source"] == "sensor.a"
    assert result["tariff"] == "sensor.live" and "price" not in result
    assert result["threshold"] == 3 and result["exclude"]


def test_settings_only_cog_and_currency_picker(setup):
    ns, hass, _, _ = setup
    settings = NS(data={"settings_only": True})
    appliance = NS(data={"source": "sensor.a"})
    flow_class = ns["DeviceCostFlow"]
    assert flow_class.async_supports_options_flow(settings)
    assert not flow_class.async_supports_options_flow(appliance)
    entries = hass.config_entries.async_entries("device_cost", False)
    entries[0].data = {"currency": "EUR"}
    entries[1].data = {"currency": "GBP"}
    flow = ns["TariffOptions"](hass)
    flow.config_entry = settings
    form = asyncio.run(flow.async_step_init())
    assert form["data_schema"]({"currency": "GBP"}) == {"currency": "GBP"}
    form = asyncio.run(flow.async_step_init({"currency": "EUR"}))
    assert form["step_id"] == "settings"
    assert form["description_placeholders"]["currency"] == "EUR"
    asyncio.run(flow.async_step_settings({"budget": 80, "minor": False}))
    assert hass.data["budgets"] == {"EUR": 80}


def test_layout_and_preserved_names(setup):
    ns, _, _, _ = setup
    update = ns["display_update"]
    for title, source, expected in [
        ("Aircon Current consumption", "sensor.aircon_current_consumption", "Aircon"),
        (
            "Spoof Solar Generation",
            "sensor.spoof_solar_generation",
            "Spoof Solar Generation",
        ),
        ("Workshop Current Power", "sensor.plug", "Workshop Current Power"),
    ]:
        entry = NS(
            title=title,
            data={
                "name": title,
                "source": source,
                "price": 0.18,
                "legacy_id": "stable",
            },
        )
        changes = update(entry)
        assert changes["title"] == expected + " costs"
        assert changes["data"]["name"] == expected
        assert (
            changes["data"]["legacy_id"] == "stable"
            and changes["data"]["price"] == 0.18
        )
        assert update(NS(**changes)) == {}
    assert (
        update(NS(title="My label", data={"name": "Fan", "source": "sensor.fan"})) == {}
    )
    assert ns["appliance_name"]("Aircon - Current power (W)") == "Aircon"
    assert ns["appliance_name"]("Spoof House Demand") == "Spoof House Demand"
    assert (
        ns["appliance_name"]("Spoof Octopus Grid Export Power")
        == "Spoof Octopus Grid Export Power"
    )
