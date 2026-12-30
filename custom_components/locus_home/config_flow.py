"""UI configuration and reauthentication flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import AccessDenied, LocusHomeApi, NoMqttCredentials, validate_access
from .auth import CannotConnect, FirebaseAuthClient, InvalidAuth, InvalidResponse, TokenManager
from .const import CONF_ENVIRONMENT, DOMAIN
from .environment import PRODUCTION, get_profile


class LocusHomeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure a Locus-Home account."""

    VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        return await self._async_sign_in("user", user_input)

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        return await self._async_sign_in("reauth_confirm", user_input)

    async def _async_sign_in(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> config_entries.ConfigFlowResult:
        errors = {}
        reauth = step_id == "reauth_confirm"
        existing_entry = self._get_reauth_entry() if reauth else None
        if reauth:
            # Reauthentication must never switch the account's environment.
            try:
                profile = get_profile(existing_entry.data.get(CONF_ENVIRONMENT))
            except ValueError:
                return self.async_abort(reason="environment_unavailable")

        if user_input is not None:
            try:
                if not reauth:
                    profile = get_profile(PRODUCTION)
                session = async_get_clientsession(self.hass)
                auth = FirebaseAuthClient(session, profile)
                tokens = await auth.sign_in(
                    user_input[CONF_EMAIL], user_input[CONF_PASSWORD]
                )
                await self.async_set_unique_id(profile.account_id(tokens.uid))
                if reauth:
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                else:
                    self._abort_if_unique_id_configured()
                data = {
                    CONF_ENVIRONMENT: profile.key,
                    "uid": tokens.uid,
                    "email": tokens.email,
                    "refresh_token": tokens.refresh_token,
                }
                manager = TokenManager(auth, data, tokens=tokens)
                await validate_access(LocusHomeApi(session, manager))
                data["refresh_token"] = manager.refresh_token
            except ValueError:
                errors["base"] = "environment_unavailable"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except AccessDenied:
                errors["base"] = "access_denied"
            except NoMqttCredentials:
                errors["base"] = "no_mqtt_credentials"
            except InvalidResponse:
                errors["base"] = "invalid_response"
            else:
                if reauth:
                    return self.async_update_reload_and_abort(existing_entry, data=data)
                return self.async_create_entry(title=profile.entry_title, data=data)

        fields = {
            vol.Required(CONF_EMAIL): TextSelector(
                TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
            ),
            vol.Required(CONF_PASSWORD): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
            ),
        }
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(fields),
            errors=errors,
        )
