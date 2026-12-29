"""Configure one appliance."""

import math
import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from . import DOMAIN

SENSOR = EntitySelector(EntitySelectorConfig(domain="sensor"))


class DeviceCostFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 3

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input:
            data = user_input
            source = self.hass.states.get(data["source"])
            unit = source.attributes.get("unit_of_measurement") if source else None
            data = {**data, "currency": data["currency"].strip().upper()}
            if not re.fullmatch("[A-Z]{3}", data["currency"]):
                errors["currency"] = "currency"
            elif unit != "W":
                errors["source"] = "unit"
            elif ("price" in data) == ("tariff" in data) or not math.isfinite(
                data.get("price", 0)
            ):
                errors["base"] = "price"
            elif not data["name"].strip():
                errors["name"] = "required"
            else:
                await self.async_set_unique_id(data["source"])
                self._abort_if_unique_id_configured()
                if any(
                    item.data["source"] == data["source"]
                    for entry in self._async_current_entries()
                    for item in entry.subentries.values()
                ):
                    return self.async_abort(reason="already_configured")
                return self.async_create_entry(
                    title=data["name"].strip(), data={**data, "unit": unit}
                )
        schema = vol.Schema(
            {
                vol.Required("name"): str,
                vol.Required("source"): EntitySelector(
                    EntitySelectorConfig(domain="sensor", device_class="power")
                ),
                vol.Optional("price"): vol.Coerce(float),
                vol.Optional("tariff"): SENSOR,
                vol.Required("minor", default=False): bool,
                vol.Required(
                    "currency",
                    default=getattr(self.hass.config, "currency", None) or "GBP",
                ): str,
                vol.Required("threshold", default=5): vol.All(
                    vol.Coerce(float), vol.Range(min=0)
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )
