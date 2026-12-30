"""Offline reauthentication tests of the integration's Home Assistant flow."""

import importlib
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from test_client import ACCOUNT, FIXTURE_A, auth, fresh_tokens


class AbortFlow(Exception):
    """Stand-in for Home Assistant's data_entry_flow.AbortFlow."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class ConfigFlow:
    """Minimal Home Assistant reauthentication contract for offline tests."""

    def __init_subclass__(cls, *, domain):
        super().__init_subclass__()

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _get_reauth_entry(self):
        return self.entry

    def _abort_if_unique_id_mismatch(self, *, reason="unique_id_mismatch"):
        if self._get_reauth_entry().unique_id != self.unique_id:
            raise AbortFlow(reason)

    def async_update_reload_and_abort(self, entry, *, data):
        entry.data = data
        return {"type": "abort", "reason": "reauth_successful"}


def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result


class ReauthTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        mocks = {
            "voluptuous": module("voluptuous"),
            "homeassistant": module("homeassistant"),
            "homeassistant.config_entries": module(
                "homeassistant.config_entries", ConfigFlow=ConfigFlow),
            "homeassistant.const": module(
                "homeassistant.const", CONF_EMAIL="email", CONF_PASSWORD="password"),
            "homeassistant.helpers": module("homeassistant.helpers"),
            "homeassistant.helpers.aiohttp_client": module(
                "homeassistant.helpers.aiohttp_client", async_get_clientsession=MagicMock()),
            "homeassistant.helpers.selector": module(
                "homeassistant.helpers.selector", TextSelector=object,
                TextSelectorConfig=object, TextSelectorType=object),
        }
        mocks["homeassistant"].config_entries = mocks["homeassistant.config_entries"]
        self.enterContext(patch.dict(sys.modules, mocks))
        self.flow_module = importlib.import_module("_locus_client_test.config_flow")
        self.enterContext(patch.object(
            self.flow_module, "get_profile", return_value=FIXTURE_A))
        self.validate_access = self.enterContext(patch.object(
            self.flow_module, "validate_access", new_callable=AsyncMock))
        self.flow = self.flow_module.LocusHomeConfigFlow()
        self.flow.hass = object()
        self.flow.entry = types.SimpleNamespace(
            unique_id=FIXTURE_A.account_id(ACCOUNT["uid"]), data=ACCOUNT.copy())

    async def test_different_account_aborts_with_translated_reason(self):
        old_data = self.flow.entry.data.copy()
        tokens = auth.Tokens(
            "other-account", "other@example.invalid", "fake-id", "other-refresh",
            fresh_tokens().expires_at, FIXTURE_A.key,
        )
        with patch.object(auth.FirebaseAuthClient, "sign_in", new_callable=AsyncMock,
                          return_value=tokens), self.assertRaises(AbortFlow) as raised:
            await self.flow.async_step_reauth_confirm({
                "email": "other@example.invalid", "password": "fake-password"})

        self.assertEqual(raised.exception.reason, "wrong_account")
        self.assertEqual(self.flow.entry.data, old_data)
        self.validate_access.assert_not_awaited()
        component = Path(__file__).resolve().parents[1] / "custom_components/locus_home"
        for path in (component / "strings.json", component / "translations/en.json"):
            translation = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                translation["config"]["abort"][raised.exception.reason],
                "Sign in with the original account.",
            )

    async def test_original_account_validates_and_updates_entry(self):
        tokens = auth.Tokens(
            ACCOUNT["uid"], ACCOUNT["email"], "fake-id", "rotated-refresh",
            fresh_tokens().expires_at, FIXTURE_A.key,
        )
        with patch.object(auth.FirebaseAuthClient, "sign_in", new_callable=AsyncMock,
                          return_value=tokens):
            result = await self.flow.async_step_reauth_confirm({
                "email": ACCOUNT["email"], "password": "fake-password"})

        self.assertEqual(result, {"type": "abort", "reason": "reauth_successful"})
        self.assertEqual(self.flow.entry.data, {**ACCOUNT, "refresh_token": "rotated-refresh"})
        self.validate_access.assert_awaited_once()
