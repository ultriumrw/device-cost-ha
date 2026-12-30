"""Discover existing watt readings without creating any entities."""

from homeassistant import config_entries
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.helpers.start import async_at_start

from . import DOMAIN


def is_watt(state):
    return bool(
        state
        and state.entity_id.startswith("sensor.")
        and state.attributes.get("unit_of_measurement") == "W"
        and not state.attributes.get("restored")
    )


def excluded(hass):
    result = set()
    for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=True):
        result.update((entry.unique_id, entry.data.get("source")))
        result.update(item.data.get("source") for item in entry.subentries.values())
    return result


def candidates(hass):
    skip = excluded(hass)
    return {
        state.entity_id: state.name
        for state in hass.states.async_all("sensor")
        if is_watt(state) and state.entity_id not in skip
    }


def register(hass):
    async def discover(source):
        if source in excluded(hass) or not is_watt(hass.states.get(source)):
            return
        if any(
            flow["context"].get("unique_id") == source
            for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        ):
            return
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_INTEGRATION_DISCOVERY},
            data={"source": source},
        )

    async def scan(_):
        for source in candidates(hass):
            await discover(source)

    @callback
    def changed(event):
        if not is_watt(event.data.get("old_state")) and is_watt(
            event.data.get("new_state")
        ):
            hass.async_create_task(discover(event.data["entity_id"]))

    @callback
    def start(_):
        hass.bus.async_listen(EVENT_STATE_CHANGED, changed)
        hass.async_create_task(scan(None))

    hass.services.async_register(DOMAIN, "rescan", scan)
    async_at_start(hass, start)
