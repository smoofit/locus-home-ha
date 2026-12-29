"""Dimmer entities using independent, confirmed percentage output."""

from __future__ import annotations

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LocusHomeConfigEntry
from .const import DOMAIN
from .device_mapping import Node, brightness_to_level, level_to_brightness
from .device_store import DeviceStore
from .mqtt_client import MqttConnection, MqttConnectionError


async def async_setup_entry(
    hass: HomeAssistant, entry: LocusHomeConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data

    @callback
    def add_nodes(nodes: tuple[Node, ...]) -> None:
        async_add_entities([
            LocusHomeDimmer(entry.unique_id, node, runtime.devices, runtime.mqtt)
            for node in nodes
        ])

    entry.async_on_unload(runtime.devices.discover("light", add_nodes))


class LocusHomeDimmer(LightEntity):
    """Independent 0–10 V output represented as a brightness-only light."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Dimmer"
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS

    def __init__(
        self, account_id: str, node: Node, devices: DeviceStore, mqtt: MqttConnection
    ) -> None:
        self._node_id = node.id
        self._nodetype = node.nodetype
        self._devices = devices
        self._mqtt = mqtt
        self._attr_unique_id = f"{account_id}:{node.id}:light"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{account_id}:{node.id}")},
            name=node.name,
            manufacturer="Smoofit",
        )
        self._last_level = 100
        self._remember_level()

    @property
    def available(self) -> bool:
        node = self._devices.node(self._node_id)
        return (node is not None and node.nodetype == self._nodetype
                and node.supports("light") and self._devices.available(self._node_id))

    @property
    def _level(self) -> int | None:
        node = self._devices.node(self._node_id)
        if node is None or node.nodetype != self._nodetype or not node.supports("light"):
            return None
        value = node.value("level")
        return value if type(value) is int else None

    @property
    def is_on(self) -> bool | None:
        level = self._level
        return None if level is None else level > 0

    @property
    def brightness(self) -> int | None:
        level = self._level
        return level_to_brightness(level) if level else None

    def _remember_level(self) -> None:
        level = self._level
        if level:
            self._last_level = level

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._devices.listen(self._node_id, self._state_updated))
        self._remember_level()

    @callback
    def _state_updated(self) -> None:
        self._remember_level()
        self.async_write_ha_state()

    async def _set_level(self, level: int) -> None:
        try:
            await self._mqtt.async_set_attribute(self._node_id, "level", level, nodetype=self._nodetype)
        except MqttConnectionError as exc:
            raise HomeAssistantError(str(exc)) from None

    async def async_turn_on(self, **kwargs) -> None:
        try:
            level = (brightness_to_level(kwargs[ATTR_BRIGHTNESS])
                     if ATTR_BRIGHTNESS in kwargs else self._last_level)
        except ValueError:
            raise HomeAssistantError("Invalid dimmer brightness") from None
        await self._set_level(level)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set_level(0)
