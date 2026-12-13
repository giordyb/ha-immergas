"""Entità Climate per Immergas Smartech Plus."""
from __future__ import annotations

import logging

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ImmergasCoordinator

_LOGGER = logging.getLogger(__name__)

PRESET_INVERNO        = "Inverno"
PRESET_ESTATE         = "Estate"
PRESET_RAFFRESCAMENTO = "Raffrescamento"
PRESET_SPENTO         = "Spento"

PRESET_TO_BOILER = {
    PRESET_INVERNO:        "3",
    PRESET_ESTATE:         "2",
    PRESET_RAFFRESCAMENTO: "4",
    PRESET_SPENTO:         "0",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data        = hass.data[DOMAIN][entry.entry_id]
    coordinators = data["coordinators"]
    client      = data["client"]
    registry = dr.async_get(hass)
    gateway_ids = {}
    entities = []
    for coordinator in coordinators:
        thing_id = coordinator.thing_id
        if thing_id not in gateway_ids:
            gateway = registry.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, thing_id)},
                name=f"Immergas {coordinator.device_name}",
                manufacturer="Immergas",
                model="Smartech Plus",
            )
            gateway_ids[thing_id] = gateway.id
        entities.append(ImmergasClimate(coordinator, client, gateway_ids[thing_id]))
    _LOGGER.debug("Immergas climate platform adding %s climate entit(y/ies)", len(entities))
    for entity in entities:
        _LOGGER.debug(
            "Immergas climate entity prepared: name=%s thing_id=%s device_n=%s unique_id=%s",
            entity._device_name,
            entity._thing_id,
            entity._device_n,
            entity.unique_id,
        )
    async_add_entities(entities)


class ImmergasClimate(CoordinatorEntity, ClimateEntity):
    """Termostato Immergas Smartech Plus."""

    _attr_has_entity_name         = True
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes              = [HVACMode.HEAT, HVACMode.AUTO]
    _attr_supported_features      = (
        ClimateEntityFeature.TARGET_TEMPERATURE |
        ClimateEntityFeature.PRESET_MODE
    )
    _attr_preset_modes            = [
        PRESET_INVERNO,
        PRESET_ESTATE,
        PRESET_RAFFRESCAMENTO,
        PRESET_SPENTO,
    ]
    _attr_min_temp                = 5.0
    _attr_max_temp                = 30.0
    _attr_target_temperature_step = 0.5

    def __init__(self, coordinator: ImmergasCoordinator, client, gateway_id: str):
        super().__init__(coordinator)
        self._client      = client
        self._device_name = coordinator.device_name
        self._thing_id    = coordinator.thing_id
        self._device_n    = coordinator.device_n
        self._attr_name = self._device_name
        self._attr_unique_id = (
            f"immergas_{self._thing_id}_climate"
            if self._device_n == 0
            else f"immergas_{self._thing_id}_{self._device_n}"
        )
        if "via_device_id" in dr.DeviceInfo.__annotations__:
            gateway_link = {"via_device_id": gateway_id}
        else:
            gateway_link = {"via_device": (DOMAIN, self._thing_id)}
        self._attr_device_info = dr.DeviceInfo(
            identifiers={(DOMAIN, f"{self._thing_id}_{self._device_n}")},
            name=self._device_name,
            manufacturer="Immergas",
            model="Smartech Plus",
            **gateway_link,
        )

    @property
    def native_current_temperature(self) -> float | None:
        return self.coordinator.data.get("current_temp")

    @property
    def native_target_temperature(self) -> float | None:
        return self.coordinator.data.get("setpoint")

    if not hasattr(ClimateEntity, "native_temperature_unit"):
        _attr_temperature_unit = _attr_native_temperature_unit
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    @property
    def hvac_mode(self):
        mode = self.coordinator.data.get("mode", 0)
        return HVACMode.AUTO if mode == 1 else HVACMode.HEAT

    @property
    def hvac_action(self):
        if self.coordinator.data.get("fire_icon"):
            return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def preset_mode(self):
        return None

    async def async_set_temperature(self, **kwargs):
        temp = kwargs.get("temperature")
        if temp is None:
            return
        temp = round(float(temp) * 2) / 2
        await self.hass.async_add_executor_job(
            self._client.set_temperature,
            self._device_name,
            self._thing_id,
            temp,
            self._device_n,
        )
        await self.coordinator.async_request_refresh()

    async def async_set_hvac_mode(self, hvac_mode):
        mode_int = 1 if hvac_mode == HVACMode.AUTO else 0
        await self.hass.async_add_executor_job(
            self._client.set_mode,
            self._device_name,
            self._thing_id,
            mode_int,
            self._device_n,
        )
        await self.coordinator.async_request_refresh()

    async def async_set_preset_mode(self, preset_mode: str):
        boiler_mode = PRESET_TO_BOILER.get(preset_mode)
        if boiler_mode is None:
            return
        await self.hass.async_add_executor_job(
            self._client.set_boiler_mode,
            self._device_name,
            self._thing_id,
            str(boiler_mode),
            45,
            self._device_n,
        )
        await self.coordinator.async_request_refresh()
