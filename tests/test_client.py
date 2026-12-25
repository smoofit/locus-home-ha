"""Offline tests of the external client contract with synthetic responses."""

import asyncio
import importlib
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import AsyncMock, MagicMock

from aiohttp import ClientConnectionError

# Load the transport modules independently of Home Assistant's runtime.
package = types.ModuleType("_locus_client_test")
package.__path__ = [
    str(Path(__file__).resolve().parents[1] / "custom_components" / "locus_home")
]
sys.modules[package.__name__] = package
auth = importlib.import_module("_locus_client_test.auth")
api = importlib.import_module("_locus_client_test.api")
environment = importlib.import_module("_locus_client_test.environment")

# Synthetic independent profiles for all client tests.
FIXTURE_A = environment.EnvironmentProfile(
    "fixture-a", "Fixture A", "a.example.invalid", "fake-a-key"
)
FIXTURE_B = environment.EnvironmentProfile(
    "fixture-b", "Fixture B", "b.example.invalid", "fake-b-key"
)

ACCOUNT = {
    "uid": "test-account", "email": "test@example.invalid",
    "refresh_token": "fake-refresh", "environment": FIXTURE_A.key,
}
SIGN_IN = {
    "localId": ACCOUNT["uid"],
    "email": ACCOUNT["email"],
    "idToken": "fake-id",
    "refreshToken": ACCOUNT["refresh_token"],
    "expiresIn": "3600",
}
REFRESH = {
    "user_id": ACCOUNT["uid"],
    "id_token": "new-fake-id",
    "refresh_token": "new-fake-refresh",
    "expires_in": "3600",
}


def switch_node(node_id, name, nodetype, state=None, online=False):
    """Build the same switch node fixture using the general attribute model."""
    return api.Node(node_id, name, nodetype, {"state": state}, online, 4 if nodetype == 13 else None)


def response(status=200, payload=None):
    """Provide an asynchronous HTTP response context manager."""
    value = MagicMock()
    value.status = status
    value.json = AsyncMock(return_value=payload)
    context = MagicMock()
    context.__aenter__.return_value = value
    return context


def fresh_tokens(expires_at=None):
    return auth.Tokens(
        ACCOUNT["uid"], ACCOUNT["email"], "fake-id", ACCOUNT["refresh_token"],
        expires_at if expires_at is not None else time.time() + 3600, FIXTURE_A.key,
    )


class FirebaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_sign_in(self):
        session = MagicMock()
        session.post.return_value = response(payload=SIGN_IN)
        tokens = await auth.FirebaseAuthClient(session, FIXTURE_A).sign_in(
            ACCOUNT["email"], "fake-password"
        )
        self.assertEqual(tokens.uid, ACCOUNT["uid"])
        self.assertEqual(tokens.id_token, "fake-id")
        self.assertNotIn("fake-id", repr(tokens))
        args, kwargs = session.post.call_args
        self.assertTrue(args[0].endswith("accounts:signInWithPassword"))
        self.assertEqual(kwargs["json"], {
            "email": ACCOUNT["email"], "password": "fake-password",
            "returnSecureToken": True,
        })
        self.assertFalse(kwargs["allow_redirects"])

    async def test_refresh(self):
        session = MagicMock()
        session.post.return_value = response(payload=REFRESH)
        tokens = await auth.FirebaseAuthClient(session, FIXTURE_A).refresh(
            ACCOUNT["refresh_token"], ACCOUNT["email"]
        )
        self.assertEqual(tokens.refresh_token, "new-fake-refresh")
        args, kwargs = session.post.call_args
        self.assertTrue(args[0].endswith("/v1/token"))
        self.assertEqual(kwargs["data"], {
            "grant_type": "refresh_token", "refresh_token": "fake-refresh"
        })
        self.assertFalse(kwargs["allow_redirects"])

    async def test_invalid_credentials(self):
        session = MagicMock()
        session.post.return_value = response(400, {
            "error": {"message": "INVALID_LOGIN_CREDENTIALS"}
        })
        with self.assertRaises(auth.InvalidAuth):
            await auth.FirebaseAuthClient(session, FIXTURE_A).sign_in("example", "fake")

    async def test_network_failure_is_sanitized(self):
        session = MagicMock()
        session.post.side_effect = ClientConnectionError("fake-private-data")
        with self.assertRaises(auth.CannotConnect) as error:
            await auth.FirebaseAuthClient(session, FIXTURE_A).sign_in("example", "fake")
        self.assertNotIn("fake-private-data", str(error.exception))

    async def test_invalid_response_is_sanitized(self):
        session = MagicMock()
        session.post.return_value = response(payload={"unexpected": "fake-private-data"})
        with self.assertRaises(auth.InvalidResponse) as error:
            await auth.FirebaseAuthClient(session, FIXTURE_A).sign_in("example", "fake")
        self.assertNotIn("fake-private-data", str(error.exception))

    async def test_temporary_service_failure(self):
        for status in (429, 503):
            with self.subTest(status=status):
                session = MagicMock()
                session.post.return_value = response(status)
                with self.assertRaises(auth.CannotConnect):
                    await auth.FirebaseAuthClient(session, FIXTURE_A).sign_in("example", "fake")


class TokenTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = MagicMock()
        self.client.profile = FIXTURE_A
        self.client.refresh = AsyncMock(
            return_value=auth.Tokens(
                ACCOUNT["uid"], ACCOUNT["email"], "new-fake-id",
                "new-fake-refresh", time.time() + 3600, FIXTURE_A.key
            )
        )
        self.persist = MagicMock()

    async def test_fresh_token_reused(self):
        manager = auth.TokenManager(self.client, ACCOUNT, tokens=fresh_tokens())
        self.assertEqual(await manager.id_token(), "fake-id")
        self.client.refresh.assert_not_awaited()

    async def test_expiry_refresh_and_rotation(self):
        manager = auth.TokenManager(
            self.client, ACCOUNT, tokens=fresh_tokens(time.time() + 15),
            on_refresh=self.persist,
        )
        self.assertEqual(await manager.id_token(), "new-fake-id")
        self.persist.assert_called_once_with("new-fake-refresh")
        self.assertEqual(manager.refresh_token, "new-fake-refresh")

    async def test_concurrent_refresh_is_single_request(self):
        manager = auth.TokenManager(self.client, ACCOUNT)
        result = await asyncio.gather(manager.id_token(), manager.id_token())
        self.assertEqual(result, ["new-fake-id", "new-fake-id"])
        self.client.refresh.assert_awaited_once()

    async def test_account_mismatch_rejected(self):
        self.client.refresh.return_value = auth.Tokens(
            "other", ACCOUNT["email"], "fake-token", "fake-refresh", time.time() + 3600, FIXTURE_A.key
        )
        manager = auth.TokenManager(self.client, ACCOUNT, on_refresh=self.persist)
        with self.assertRaises(auth.InvalidAuth):
            await manager.id_token()
        self.persist.assert_not_called()


class ApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = MagicMock()
        self.tokens = MagicMock()
        self.tokens.profile = FIXTURE_A
        self.tokens.id_token = AsyncMock(return_value="fake-id")
        self.client = api.LocusHomeApi(self.session, self.tokens)

    async def test_validate_both_endpoints(self):
        self.session.get.side_effect = [
            response(payload=[{"username": "fake-user", "pw_text": "fake-password"}]),
            response(payload=[{
                "id": 123, "name": "Test device", "nodetype": 1,
                "extra": "not kept"
            }]),
        ]
        data = await api.validate_access(self.client)
        self.assertEqual(data.mqtt_credentials[0].username, "fake-user")
        self.assertEqual(data.nodes, (switch_node(123, "Test device", 1),))
        self.assertNotIn("fake-password", repr(data.mqtt_credentials))
        self.assertNotIn("fake-password", repr(data))
        args = self.session.get.call_args_list
        self.assertTrue(args[0].args[0].endswith("/mqttuserclients/"))
        self.assertTrue(args[1].args[0].endswith("/nodes/"))
        for call in args:
            self.assertEqual(call.kwargs["headers"], {"Authorization": "Bearer fake-id"})
            self.assertFalse(call.kwargs["allow_redirects"])

    async def test_401_refresh_and_retry(self):
        self.tokens.id_token.side_effect = ["fake-id", "new-fake-id"]
        self.session.get.side_effect = [response(401), response(payload=[])]
        self.assertEqual(await self.client.get_nodes(), ())
        self.tokens.id_token.assert_awaited_with(rejected_token="fake-id")
        self.assertEqual(
            self.session.get.call_args.kwargs["headers"],
            {"Authorization": "Bearer new-fake-id"}
        )

    async def test_second_401_stops(self):
        self.session.get.side_effect = [response(401), response(401)]
        with self.assertRaises(auth.InvalidAuth):
            await self.client.get_nodes()
        self.assertEqual(self.session.get.call_count, 2)

    async def test_forbidden_no_retry(self):
        self.session.get.return_value = response(403)
        with self.assertRaises(api.AccessDenied):
            await self.client.get_nodes()
        self.session.get.assert_called_once()

    async def test_no_credentials(self):
        for entry in (response(404), response(payload=[])):
            self.session.get.return_value = entry
            with self.assertRaises(api.NoMqttCredentials):
                await self.client.get_mqtt_credentials()

    async def test_missing_credential_field(self):
        self.session.get.return_value = response(payload=[{"username": "fake-user"}])
        with self.assertRaises(auth.InvalidResponse):
            await self.client.get_mqtt_credentials()

    async def test_switch_fields_only_from_supported_devices(self):
        self.session.get.return_value = response(payload=[
            {"id": 1, "name": "Switch", "nodetype": 1,
             "data": {"state": 1, "status": 1, "other": "not kept"}},
            {"id": 2, "name": "MPC", "nodetype": 13,
             "data": {"state": 0, "status": 2, "config": 4}},
            {"id": 3, "name": "Other", "nodetype": 99,
             "data": {"state": 1, "status": 1}},
            {"id": 4, "name": "Unknown", "nodetype": 1,
             "data": {"state": True, "status": True}},
        ])
        nodes = await self.client.get_nodes()
        self.assertEqual(nodes, (
            switch_node(1, "Switch", 1, True, True),
            switch_node(2, "MPC", 13, False, False),
            switch_node(4, "Unknown", 1),
        ))
        self.assertNotIn("not kept", repr(nodes))

    async def test_multiple_credentials_rejected(self):
        item = {"username": "fake-user", "pw_text": "fake-password"}
        self.session.get.return_value = response(payload=[item, item])
        with self.assertRaises(auth.InvalidResponse):
            await self.client.get_mqtt_credentials()

    async def test_duplicate_node_ids_rejected(self):
        self.session.get.return_value = response(payload=[
            {"id": 123, "name": "Switch", "nodetype": 1},
            {"id": 123, "name": "Other", "nodetype": 99},
        ])
        with self.assertRaises(auth.InvalidResponse):
            await self.client.get_nodes()

    async def test_no_nodes_is_valid(self):
        self.session.get.return_value = response(payload=[])
        self.assertEqual(await self.client.get_nodes(), ())

    async def test_invalid_nodes(self):
        for payload in ({}, [{"id": True, "name": "Test", "nodetype": 1}]):
            self.session.get.return_value = response(payload=payload)
            with self.assertRaises(auth.InvalidResponse):
                await self.client.get_nodes()

    async def test_redirect_not_followed(self):
        self.session.get.return_value = response(302)
        with self.assertRaises(auth.InvalidResponse):
            await self.client.get_nodes()
        self.session.get.assert_called_once()

    async def test_temporary_api_error(self):
        self.session.get.return_value = response(503)
        with self.assertRaises(auth.CannotConnect):
            await self.client.get_nodes()


class EnvironmentTests(unittest.IsolatedAsyncioTestCase):
    def test_only_production_environment_is_available(self):
        self.assertEqual(set(environment.PROFILES), {"production"})
        prod = environment.get_profile("production")
        self.assertEqual(prod.account_id("test-account"), "production:test-account")
        self.assertEqual(prod.mqtt_hostname, prod.hostname)
        self.assertTrue(prod.api_base_url.startswith("https://"))
        self.assertTrue(prod.mqtt_port)
        self.assertEqual(prod.mqtt_transport, "websockets")
        for unknown in ("development", "staging", "https://example.invalid", "", None, []):
            with self.subTest(unknown=unknown), self.assertRaises(ValueError):
                environment.get_profile(unknown)

    def test_account_identity_namespaced(self):
        self.assertNotEqual(FIXTURE_A.account_id(ACCOUNT["uid"]), FIXTURE_B.account_id(ACCOUNT["uid"]))

    def test_cannot_restore_account_in_wrong_environment(self):
        client = auth.FirebaseAuthClient(MagicMock(), FIXTURE_B)
        with self.assertRaises(auth.InvalidAuth):
            auth.TokenManager(client, ACCOUNT)

    def test_cannot_seed_manager_with_token_from_other_environment(self):
        client = auth.FirebaseAuthClient(MagicMock(), FIXTURE_B)
        with self.assertRaises(auth.InvalidAuth):
            auth.TokenManager(
                client, {**ACCOUNT, "environment": FIXTURE_B.key}, tokens=fresh_tokens()
            )

    async def test_refresh_rejects_other_environment_session(self):
        client = MagicMock()
        client.profile = FIXTURE_A
        client.refresh = AsyncMock(return_value=auth.Tokens(
            ACCOUNT["uid"], ACCOUNT["email"], "fake-id", "fake-refresh",
            time.time() + 3600, FIXTURE_B.key,
        ))
        persist = MagicMock()
        manager = auth.TokenManager(client, ACCOUNT, on_refresh=persist)
        with self.assertRaises(auth.InvalidAuth):
            await manager.id_token()
        persist.assert_not_called()

    async def test_signin_refresh_and_rest_use_same_profile(self):
        for profile in (FIXTURE_A, FIXTURE_B, *environment.PROFILES.values()):
            with self.subTest(profile=profile.key):
                session = MagicMock()
                session.post.side_effect = [
                    response(payload=SIGN_IN), response(payload=REFRESH),
                ]
                firebase = auth.FirebaseAuthClient(session, profile)
                tokens = await firebase.sign_in(ACCOUNT["email"], "fake-password")
                self.assertEqual(tokens.environment, profile.key)
                session.get.side_effect = [response(401), response(payload=[])]
                account = {**ACCOUNT, "environment": profile.key}
                manager = auth.TokenManager(firebase, account, tokens=tokens)
                await api.LocusHomeApi(session, manager).get_nodes()
                for call in session.post.call_args_list:
                    self.assertEqual(call.kwargs["params"]["key"], profile.firebase_api_key)
                for call in session.get.call_args_list:
                    self.assertEqual(call.args[0], f"{profile.api_base_url}/nodes/")
                self.assertEqual(manager.refresh_token, "new-fake-refresh")
