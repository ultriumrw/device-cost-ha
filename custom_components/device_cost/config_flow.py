"""Configure one discovered appliance or select several existing watt sensors."""

import math
import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import UnknownFlow
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.helpers.storage import Store

from . import BUDGETS, DOMAIN, SETTINGS_ID, UPDATED
from .discovery import candidates, excluded, is_watt
from .naming import SETTINGS_TITLE, appliance_name, cost_title


def validate(data):
    if not re.fullmatch("[A-Z]{3}", data["currency"]):
        return {"currency": "currency"}
    if ("price" in data) == ("tariff" in data) or not math.isfinite(
        data.get("price", 0)
    ):
        return {"base": "price"}
    return {}


def tariff_store(hass):
    return Store(hass, 1, f"{DOMAIN}.default_tariff")


class TariffOptions(config_entries.OptionsFlow):
    """Manage shared settings from the single summary entry."""

    async def async_step_init(self, user_input=None):
        if self.config_entry.data.get("settings_only"):
            currencies = sorted(
                {
                    e.data["currency"]
                    for e in self.hass.config_entries.async_entries(
                        DOMAIN, include_ignore=False
                    )
                    if "currency" in e.data
                }
            )
            if len(currencies) > 1 and not hasattr(self, "_currency"):
                if not user_input:
                    return self.async_show_form(
                        step_id="init",
                        data_schema=vol.Schema(
                            {vol.Required("currency"): vol.In(currencies)}
                        ),
                    )
                self._currency = user_input["currency"]
                return await self.async_step_settings()
            if currencies:
                self._currency = currencies[0]
        return await self._settings(user_input, "init")

    async def async_step_settings(self, user_input=None):
        return await self._settings(user_input, "settings")

    async def _settings(self, user_input, step):
        store = tariff_store(self.hass)
        shared = await store.async_load() or {}
        currency = (
            getattr(self, "_currency", None)
            or self.config_entry.data.get("currency")
            or self.hass.config.currency
            or "GBP"
        )
        budgets = self.hass.data[BUDGETS]
        if user_input is not None:
            new = {
                key: user_input[key] for key in ("tariff", "minor") if key in user_input
            }
            if "tariff" not in new:
                new = {}
            alert_key = f"notify_{currency}"
            notify = user_input.get("notify", False)
            changed = notify != budgets.get(alert_key, False)
            budget = user_input.get("budget", 0)
            if changed or budget != budgets.get(currency, 0):
                if notify:
                    budgets[alert_key] = True
                else:
                    budgets.pop(alert_key, None)
                if budget:
                    budgets[currency] = budget
                else:
                    budgets.pop(currency, None)
                await Store(self.hass, 1, BUDGETS).async_save(dict(budgets))
                async_dispatcher_send(self.hass, UPDATED, currency)
            await store.async_save(new)
            manager = self.hass.config_entries
            for entry in manager.async_entries(DOMAIN, include_ignore=False):
                old = entry.data
                if "source" not in old:
                    continue
                if not old.get("shared_tariff") and not (
                    new and user_input.get("apply_all")
                ):
                    continue
                data = dict(old)
                if new:
                    data.pop("price", None)
                    data.update(new, shared_tariff=True)
                else:
                    data.pop("shared_tariff", None)
                if data != old:
                    manager.async_update_entry(entry, data=data)
                    if entry.state is config_entries.ConfigEntryState.LOADED:
                        manager.async_schedule_reload(entry.entry_id)
            # Refresh waiting discovery forms without submitting any selections.
            for flow in manager.flow.async_progress_by_handler(DOMAIN):
                if (
                    flow["context"].get("source")
                    != config_entries.SOURCE_INTEGRATION_DISCOVERY
                ):
                    continue
                try:
                    await manager.flow.async_configure(flow["flow_id"], None)
                except UnknownFlow:
                    continue
            return self.async_create_entry(title="", data={})
        schema = vol.Schema(
            {
                vol.Optional("tariff"): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                vol.Required("minor", default=shared.get("minor", False)): bool,
                vol.Required("apply_all", default=False): bool,
                vol.Required(
                    "notify", default=budgets.get(f"notify_{currency}", False)
                ): bool,
                vol.Required("budget", default=budgets.get(currency, 0)): vol.All(
                    vol.Coerce(float), vol.Range(min=0, max=1_000_000_000)
                ),
            }
        )
        return self.async_show_form(
            step_id=step,
            description_placeholders={"currency": currency},
            data_schema=self.add_suggested_values_to_schema(schema, shared),
        )


class DeviceCostFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 3

    @classmethod
    @callback
    def async_supports_options_flow(cls, config_entry):
        return bool(config_entry.data.get("settings_only"))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return TariffOptions()

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        old = entry.data
        if "source" not in old:
            return self.async_abort(reason="use_settings")
        errors = {}
        if user_input is not None:
            data = dict(old)
            for key in ("tariff", "price", "shared_tariff"):
                data.pop(key, None)
            data.update(user_input)
            data["name"] = data["name"].strip()
            if data.pop("follow", False):
                shared = await tariff_store(self.hass).async_load()
                if shared:
                    data.pop("price", None)
                    data.update(shared, shared_tariff=True)
                else:
                    errors["base"] = "missing_shared"
            if not errors:
                errors = validate(data)
            if not data["name"]:
                errors["name"] = "required"
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, title=cost_title(data["name"]), data=data
                )
        schema = vol.Schema(
            {
                vol.Required("name"): str,
                vol.Required("exclude", default=old.get("exclude", False)): bool,
                vol.Required("follow", default=old.get("shared_tariff", False)): bool,
                vol.Optional("price"): vol.Coerce(float),
                vol.Optional("tariff"): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                vol.Required("minor", default=old.get("minor", False)): bool,
                vol.Required("threshold", default=old["threshold"]): vol.All(
                    vol.Coerce(float), vol.Range(min=0)
                ),
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            errors=errors,
            description_placeholders={
                "source": old["source"],
                "currency": old["currency"],
            },
            data_schema=self.add_suggested_values_to_schema(
                schema,
                user_input
                if user_input is not None
                else {**old, "name": old.get("name", entry.title)},
            ),
        )

    async def async_step_integration_discovery(self, discovery_info):
        source = discovery_info["source"]
        await self.async_set_unique_id(source)
        self._abort_if_unique_id_configured()
        state = self.hass.states.get(source)
        if not is_watt(state):
            return self.async_abort(reason="unavailable")
        self.context["title_placeholders"] = {"name": state.name}
        self._source = source
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        return await self._form(user_input, self._source)

    async def async_step_user(self, user_input=None):
        return await self._form(user_input, None)

    async def async_step_import(self, data):
        """Set up the shared options row or a user-selected batch item."""
        if data.get("settings_only"):
            await self.async_set_unique_id(SETTINGS_ID)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=SETTINGS_TITLE, data={"settings_only": True}
            )
        return await self._create(data)

    async def _create(self, data):
        source = data["source"]
        if source in excluded(self.hass):
            return self.async_abort(reason="already_configured")
        if not is_watt(self.hass.states.get(source)):
            return self.async_abort(reason="unavailable")
        await self.async_set_unique_id(source, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=cost_title(data["name"]), data={**data, "layout_version": 1}
        )

    async def _form(self, user_input, source):
        available = candidates(self.hass)
        if source and source not in available:
            return self.async_abort(
                reason="already_configured"
                if source in excluded(self.hass)
                else "unavailable"
            )
        if not available:
            return self.async_abort(reason="no_sensors")
        shared = await tariff_store(self.hass).async_load() or {}
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            selected = (
                [source] if source else list(dict.fromkeys(data.pop("sources", [])))
            )
            name = data.pop("name", "").strip()
            data["currency"] = data["currency"].strip().upper()
            errors = validate(data)
            if not selected or any(item not in available for item in selected):
                errors["base"] = "unavailable"
            elif len(selected) > 1 and name:
                errors["name"] = "multiple_names"
            if not errors:
                if shared and all(
                    data.get(key) == value for key, value in shared.items()
                ):
                    data["shared_tariff"] = True
                items = [
                    dict(
                        data,
                        source=item,
                        name=name or appliance_name(available[item]),
                        unit="W",
                    )
                    for item in selected
                ]
                for additional in items[1:]:
                    await self.hass.config_entries.flow.async_init(
                        DOMAIN,
                        context={"source": config_entries.SOURCE_IMPORT},
                        data=additional,
                    )
                return await self._create(items[0])

        fields = {}
        if not source:
            fields[vol.Required("sources")] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        {"value": item, "label": f"{label} ({item})"}
                        for item, label in sorted(available.items())
                    ],
                    multiple=True,
                    mode="dropdown",
                )
            )
        defaults = shared or next(
            (
                e.data
                for e in self._async_current_entries()
                if "source" in e.data and "price" in e.data
            ),
            {},
        )
        fields.update(
            {
                vol.Optional("name"): str,
                vol.Optional("exclude", default=False): bool,
                vol.Optional("price"): vol.Coerce(float),
                vol.Optional("tariff"): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                vol.Required("minor", default=defaults.get("minor", False)): bool,
                vol.Required(
                    "currency",
                    default=defaults.get("currency")
                    or self.hass.config.currency
                    or "GBP",
                ): str,
                vol.Required("threshold", default=5): vol.All(
                    vol.Coerce(float), vol.Range(min=0)
                ),
            }
        )
        suggested = {
            key: defaults[key] for key in ("price", "tariff") if key in defaults
        }
        if source:
            suggested["name"] = appliance_name(available[source])
        return self.async_show_form(
            step_id="confirm" if source else "user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(fields), user_input if user_input is not None else suggested
            ),
            description_placeholders={"source": source} if source else {},
            errors=errors,
        )
