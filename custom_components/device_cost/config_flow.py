"""Configure one discovered appliance or select several existing watt sensors."""

import math
import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
)

from . import DOMAIN
from .discovery import candidates, excluded, is_watt


def validate(data):
    if not re.fullmatch("[A-Z]{3}", data["currency"]):
        return {"currency": "currency"}
    if ("price" in data) == ("tariff" in data) or not math.isfinite(
        data.get("price", 0)
    ):
        return {"base": "price"}
    return {}


class DeviceCostFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 3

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
        """Only called for additional sensors explicitly selected in the form."""
        return await self._create(data)

    async def _create(self, data):
        source = data["source"]
        if source in excluded(self.hass):
            return self.async_abort(reason="already_configured")
        if not is_watt(self.hass.states.get(source)):
            return self.async_abort(reason="unavailable")
        await self.async_set_unique_id(source, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=data["name"], data=data)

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
                items = [
                    dict(data, source=item, name=name or available[item], unit="W")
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
        defaults = next(
            (
                e.data
                for e in self._async_current_entries()
                if "source" in e.data and ("price" in e.data or "tariff" in e.data)
            ),
            {},
        )
        fields.update(
            {
                vol.Optional("name"): str,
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
            suggested["name"] = available[source]
        return self.async_show_form(
            step_id="confirm" if source else "user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(fields), user_input if user_input is not None else suggested
            ),
            description_placeholders={"source": source} if source else {},
            errors=errors,
        )
