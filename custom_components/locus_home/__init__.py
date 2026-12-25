"""Locus-Home integration bootstrap."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import ssl

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AccessDenied, LocusHomeApi, NoMqttCredentials
from .auth import CannotConnect, FirebaseAuthClient, InvalidAuth, InvalidResponse, TokenManager
from .const import CONF_ENVIRONMENT
from .environment import get_profile
from .mqtt_client import MqttConnection, MqttConnectionError
from .device_mapping import supported_platforms
from .device_store import DeviceStore

_LOGGER = logging.getLogger(__name__)
_PLATFORMS = [Platform(platform) for platform in sorted(supported_platforms())]


@dataclass(repr=False)
class IntegrationRuntime:
    """Validated account data and its owned MQTT connection."""

    mqtt: MqttConnection
    devices: DeviceStore


type LocusHomeConfigEntry = ConfigEntry[IntegrationRuntime]


async def async_migrate_entry(hass: HomeAssistant, entry: LocusHomeConfigEntry) -> bool:
    """Reject unsupported legacy entries; never migrate account environments."""
    return entry.version == 2


async def async_setup_entry(hass: HomeAssistant, entry: LocusHomeConfigEntry) -> bool:
    """Restore the account and validate API access in the selected environment."""
    try:
        profile = get_profile(entry.data.get(CONF_ENVIRONMENT))
    except ValueError:
        raise ConfigEntryAuthFailed("Account configuration unavailable; use a Locus-Home production account") from None

    data = {
        key: entry.data.get(key)
        for key in ("uid", "email", "refresh_token", CONF_ENVIRONMENT)
    }
    if not all(isinstance(value, str) and value for value in data.values()):
        raise ConfigEntryAuthFailed("Account credentials missing")

    if entry.unique_id != profile.account_id(data["uid"]):
        raise ConfigEntryAuthFailed("Account environment mismatch")

    def persist_refresh_token(token: str) -> None:
        data["refresh_token"] = token
        hass.config_entries.async_update_entry(entry, data=dict(data))

    session = async_get_clientsession(hass)
    manager = TokenManager(
        FirebaseAuthClient(session, profile), data, on_refresh=persist_refresh_token
    )
    try:
        api = LocusHomeApi(session, manager)
        credentials = await api.get_mqtt_credentials()
        tls_context = await hass.async_add_executor_job(ssl.create_default_context)
        devices = DeviceStore()
        mqtt = MqttConnection(
            api,
            credentials,
            tls_context,
            on_auth_failed=lambda: entry.async_start_reauth(hass),
            devices=devices,
        )
        await mqtt.async_start(
            lambda coroutine: entry.async_create_background_task(
                hass, coroutine, "locus_home_mqtt"
            )
        )
        entry.runtime_data = IntegrationRuntime(mqtt, devices)
    except (InvalidAuth, AccessDenied):
        raise ConfigEntryAuthFailed("Account access rejected") from None
    except (CannotConnect, InvalidResponse, NoMqttCredentials, MqttConnectionError) as exc:
        raise ConfigEntryNotReady(str(exc)) from None

    # Drop legacy stored ID tokens and expiry fields after successful setup.
    hass.config_entries.async_update_entry(entry, data=dict(data))
    try:
        await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)
    except BaseException:
        await mqtt.async_stop()
        raise
    _LOGGER.info("Locus-Home account API access validated")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LocusHomeConfigEntry) -> bool:
    """Unload device entities and close the account connection."""
    if not await hass.config_entries.async_unload_platforms(entry, _PLATFORMS):
        return False
    await entry.runtime_data.mqtt.async_stop()
    return True
