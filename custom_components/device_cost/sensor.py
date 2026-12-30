"""Event-driven cost sensors."""

import logging
import math
from datetime import timedelta
from time import monotonic

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt

from . import BUDGETS, DOMAIN, UPDATED
from .ledger import PREVIOUS, Ledger, snapshot, summary

COST_ICONS = {
    "today": "mdi:calendar-today",
    "week": "mdi:calendar-week",
    "month": "mdi:calendar-month",
    "total": "mdi:wallet",
}

COST_NAMES = {
    "total": "total cost",
    "today": "daily cost",
    "week": "weekly cost",
    "month": "monthly cost",
}


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data.get("settings_only"):
        setup_summaries(hass, entry, async_add_entities)
        return
    if "source" in entry.data:
        await setup_service(hass, entry, entry, async_add_entities)
    # Continue reading older multi-appliance configurations.
    for service in entry.subentries.values():
        await setup_service(hass, entry, service, async_add_entities)


def cost_device_info(hass, service):
    """Link by identity only so the source integration owns device metadata."""
    source = er.async_get(hass).async_get(service.data["source"])
    if source and source.device_id:
        device = dr.async_get(hass).async_get(source.device_id)
        if device and not getattr(device, "parent_device_id", None):
            if device.identifiers:
                return DeviceInfo(identifiers=set(device.identifiers))
            if device.connections:
                return DeviceInfo(connections=set(device.connections))
    return DeviceInfo(
        identifiers={
            (
                DOMAIN,
                service.data.get("previous_device")
                or getattr(service, "subentry_id", None)
                or service.entry_id,
            )
        },
        name=service.title,
        entry_type=DeviceEntryType.SERVICE,
        model="Electricity cost",
    )


async def setup_service(hass, entry, service, async_add_entities):
    cfg = service.data
    sub_id = getattr(service, "subentry_id", None)
    key_id = cfg.get("legacy_id", sub_id or entry.entry_id)
    power = cfg["unit"] in ("W", "kW")
    store = Store(hass, 1, f"{DOMAIN}.{key_id}")
    ledger = Ledger(await store.async_load() or {}, power, cfg["threshold"])
    coordinator = DataUpdateCoordinator(
        hass, logging.getLogger(__name__), name=service.title, config_entry=entry
    )
    watched = [cfg["source"]]
    if "tariff" in cfg:
        watched.append(cfg["tariff"])

    def read(entity_id, unit=None):
        state = hass.states.get(entity_id)
        if not state or (unit and state.attributes.get("unit_of_measurement") != unit):
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        return value if math.isfinite(value) else None

    entry.runtime_data.append((store, ledger))
    next_save = 0
    rows = hass.data.setdefault(DOMAIN, {})
    currency = cfg["currency"]

    @callback
    def remove():
        rows.pop(key_id, None)
        async_dispatcher_send(hass, UPDATED, currency)

    entry.async_on_unload(remove)

    @callback
    def refresh(_):
        nonlocal next_save
        value = read(cfg["source"], cfg["unit"])
        if value is not None:
            value = max(0, value) / (1000 if cfg["unit"] in ("W", "Wh") else 1)
        rate = read(cfg["tariff"]) if "tariff" in cfg else cfg["price"]
        if rate is not None and cfg["minor"]:
            rate /= 100
        now = dt.now()
        ledger.update(now, value, rate)
        result = snapshot(ledger.book, now)
        if power:
            result["cycle"] = ledger.book.get("cycle")
            result["hourly"] = (
                value * rate if value is not None and rate is not None else None
            )
        rows[key_id] = (
            currency,
            dict(result, name=service.title, source=cfg["source"], rate=rate),
        )
        async_dispatcher_send(hass, UPDATED, currency)
        coordinator.async_set_updated_data(result)
        if monotonic() >= next_save:
            store.async_delay_save(lambda: dict(ledger.book), 5)
            next_save = monotonic() + 30

    refresh(None)
    entry.async_on_unload(async_track_state_change_event(hass, watched, refresh))
    entry.async_on_unload(
        async_track_time_interval(hass, refresh, timedelta(minutes=1))
    )
    device_info = cost_device_info(hass, service)
    async_add_entities(
        [
            CostSensor(coordinator, service, key_id, key, device_info)
            for key in COST_NAMES
        ],
        config_subentry_id=sub_id,
    )


class CostSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator, service, key_id, key, device_info):
        super().__init__(coordinator)
        self.key = key
        self._attr_icon = COST_ICONS[key]
        self._attr_unique_id = f"{key_id}_{key}"
        if key != "total":
            self._attr_state_class = None
        self._attr_name = COST_NAMES[key].capitalize()
        self._attr_device_info = device_info
        self._attr_native_unit_of_measurement = service.data["currency"]
        self.source = service.data["source"]

    @property
    def native_value(self):
        return round(self.coordinator.data[self.key], 6)

    @property
    def extra_state_attributes(self):
        if self.key != "total":
            keys = [PREVIOUS[self.key], self.key + "_difference"]
            if self.key == "month":
                keys.append("projected_month")
            return {"source": self.source, **rounded(self.coordinator.data, keys)}
        return {
            "source": self.source,
            **{
                key: round(value, 6) if value is not None else None
                for key, value in self.coordinator.data.items()
                if key != "total"
            },
        }


def rounded(data, keys):
    return {key: round(data[key], 6) if data[key] is not None else None for key in keys}


def setup_summaries(hass, entry, async_add_entities):
    summaries = {}

    @callback
    def update(currency):
        rows = [
            row for unit, row in hass.data.get(DOMAIN, {}).values() if unit == currency
        ]
        data = summary(rows, hass.data.get(BUDGETS, {}).get(currency))
        if currency not in summaries:
            if not rows:
                return
            coordinator = DataUpdateCoordinator(
                hass,
                logging.getLogger(__name__),
                name=f"Device Cost {currency}",
                config_entry=entry,
            )
            summaries[currency] = coordinator
            coordinator.async_set_updated_data(data)
            async_add_entities([SummarySensor(coordinator, currency)])
        else:
            summaries[currency].async_set_updated_data(data)

    entry.async_on_unload(async_dispatcher_connect(hass, UPDATED, update))
    for currency in {unit for unit, _ in hass.data.get(DOMAIN, {}).values()}:
        update(currency)


class SummarySensor(CoordinatorEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_icon = "mdi:cash-multiple"

    def __init__(self, coordinator, currency):
        super().__init__(coordinator)
        self._attr_unique_id = f"combined_month_{currency}"
        self._attr_name = f"Device Cost monthly summary {currency}"
        self._attr_native_unit_of_measurement = currency

    @property
    def available(self):
        return super().available and self.coordinator.data["appliance_count"] > 0

    @property
    def native_value(self):
        value = self.coordinator.data["month"]
        return round(value, 6) if value is not None else None

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        return {
            **rounded(data, data.keys() - {"month", "top_five"}),
            "top_five": data["top_five"],
        }
