"""Switch entities backed by the account's confirmed state."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LocusHomeConfigEntry
from .device_mapping import Node
from .const import DOMAIN
from .mqtt_client import MqttConnection, MqttConnectionError
from .device_store import DeviceStore


async def async_setup_entry(
    hass: HomeAssistant, entry: LocusHomeConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data

    @callback
    def add_nodes(nodes: tuple[Node, ...]) -> None:
        async_add_entities([
            LocusHomeSwitch(entry.unique_id, node, runtime.devices, runtime.mqtt)
            for node in nodes
        ])

    entry.async_on_unload(runtime.devices.discover("switch", add_nodes))


class LocusHomeSwitch(SwitchEntity):
    """One on/off entity for a supported account device."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = None

    def __init__(
        self, account_id: str, node: Node, devices: DeviceStore, mqtt: MqttConnection
    ) -> None:
        self._node_id = node.id
        self._devices = devices
        self._nodetype = node.nodetype
        self._mqtt = mqtt
        self._attr_unique_id = f"{account_id}:{node.id}:switch"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{account_id}:{node.id}")},
            name=node.name,
            manufacturer="Smoofit",
        )

    @property
    def available(self) -> bool:
        node = self._devices.node(self._node_id)
        return (node is not None and node.nodetype == self._nodetype
                and node.supports("switch") and self._devices.available(self._node_id))

    @property
    def is_on(self) -> bool | None:
        node = self._devices.node(self._node_id)
        value = node.value("state") if node is not None else None
        return value if type(value) is bool else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._devices.listen(self._node_id, self._state_updated))

    @callback
    def _state_updated(self) -> None:
        self.async_write_ha_state()

    async def _set_state(self, state: bool) -> None:
        try:
            await self._mqtt.async_set_attribute(self._node_id, "state", state, nodetype=self._nodetype)
        except MqttConnectionError as exc:
            raise HomeAssistantError(str(exc)) from None

    async def async_turn_on(self, **kwargs) -> None:
        await self._set_state(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set_state(False)
