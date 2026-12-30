"""Device Cost appliance entries."""

from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import Platform
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .naming import display_update

DOMAIN = "device_cost"
BUDGETS = f"{DOMAIN}.budgets"
ALERTS = f"{DOMAIN}.alerts"
UPDATED = f"{DOMAIN}_summary_updated"
SETTINGS_ID = "shared_tariff_settings"


async def ensure_settings_entry(hass):
    """Ensure shared options and summary sensors have an entry."""
    if hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, SETTINGS_ID):
        return
    await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_IMPORT}, data={"settings_only": True}
    )


async def async_migrate_entry(hass, entry):
    """Reuse the existing entry and storage key for a single appliance."""
    if entry.version > 3:
        return False
    if len(entry.subentries) == 1:
        item = next(iter(entry.subentries.values()))
        registry = er.async_get(hass)
        data = dict(item.data)
        data.setdefault("legacy_id", item.subentry_id)
        data["previous_device"] = item.subentry_id
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if (
                entity.platform == DOMAIN
                and entity.config_subentry_id == item.subentry_id
            ):
                registry.async_update_entity(entity.entity_id, config_subentry_id=None)
        hass.config_entries.async_update_entry(
            entry, title=item.title, unique_id=data["source"], data=data
        )
        hass.config_entries.async_remove_subentry(entry, item.subentry_id)
    hass.config_entries.async_update_entry(entry, version=3)
    return True


async def async_setup_entry(hass, entry):
    changes = display_update(entry)
    if changes:
        hass.config_entries.async_update_entry(entry, **changes)
    entry.runtime_data = []
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    if entry.data.get("settings_only"):
        return True
    hass.async_create_task(ensure_settings_entry(hass))
    # Only adjust a registry record owned by Device Cost. Never rename a
    # source integration's device or a name set by the user.
    if "source" in entry.data:
        registry = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if (
                getattr(device, "config_entry_id", None) == entry.entry_id
                and not device.name_by_user
                and device.name != entry.data.get("name")
                and entry.data.get("name")
            ):
                registry.async_update_device(device.id, name=entry.data["name"])
    previous = entry.data.get("previous_device")
    if not previous:
        return True
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    old = devices.async_get_device(identifiers={(DOMAIN, previous)})
    source = entities.async_get(entry.data["source"])
    if (
        old
        and old.config_entries == {entry.entry_id}
        and source
        and source.device_id
        and source.device_id != old.id
        and not er.async_entries_for_device(
            entities, old.id, include_disabled_entities=True
        )
    ):
        moved = [
            e
            for e in er.async_entries_for_config_entry(entities, entry.entry_id)
            if e.platform == DOMAIN and e.device_id == source.device_id
        ]
        if len(moved) == 4:
            devices.async_update_device(old.id, remove_config_entry_id=entry.entry_id)
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR]):
        return False
    for store, ledger in entry.runtime_data:
        await store.async_save(dict(ledger.book))
    return True


async def async_remove_entry(hass, entry):
    if "source" in entry.data:
        key = entry.data.get("legacy_id", entry.entry_id)
        await Store(hass, 1, f"{DOMAIN}.{key}").async_remove()
    for service in entry.subentries.values():
        key = service.data.get("legacy_id", service.subentry_id)
        await Store(hass, 1, f"{DOMAIN}.{key}").async_remove()


async def async_setup(hass, config):
    """Start discovery once, independently of individual appliance entries."""
    from .discovery import register

    hass.data[BUDGETS] = await Store(hass, 1, BUDGETS).async_load() or {}
    alert_store = Store(hass, 1, ALERTS)
    hass.data[ALERTS] = (alert_store, await alert_store.async_load() or {})
    url = "/device_cost/device-cost-card.js"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                url, str(Path(__file__).with_name("device-cost-card.js")), False
            )
        ]
    )
    frontend.add_extra_js_url(hass, f"{url}?v=0.9.0")
    register(hass)
    return True
