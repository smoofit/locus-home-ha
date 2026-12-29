"""Offline and loopback MQTT connection tests using synthetic accounts."""

import asyncio
import importlib
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import aiomqtt
from aiohttp import web, WSMsgType

from test_client import api, auth, environment, switch_node
from test_switch import store

mqtt = importlib.import_module("_locus_client_test.mqtt_client")
CREDENTIALS = (api.MqttCredentials("fake-user", "fake-password"),)


def fake_api(profile=None):
    account_api = MagicMock()
    account_api.profile = profile or environment.EnvironmentProfile(
        "fixture-a", "Fixture A", "example.invalid", "fake-key",
        mqtt_port=9883, mqtt_transport="websockets", mqtt_websocket_path="/",
        mqtt_root_topic="root",
    )
    account_api.get_mqtt_credentials = AsyncMock(return_value=CREDENTIALS)
    account_api.get_nodes = AsyncMock(return_value=(
        switch_node(123, "Test switch", 1, False, True),
        switch_node(124, "Offline switch", 13, False, False),
    ))
    return account_api


def context():
    return ssl.create_default_context()


class MqttUnitTests(unittest.IsolatedAsyncioTestCase):
    async def test_initial_connection_parameters(self):
        account_api = fake_api()
        tls = context()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, tls)
        with patch.object(aiomqtt, "Client") as factory:
            connection._client(CREDENTIALS)
        kwargs = factory.call_args.kwargs
        self.assertEqual(kwargs["hostname"], "example.invalid")
        self.assertEqual(kwargs["port"], 9883)
        self.assertEqual(kwargs["transport"], "websockets")
        self.assertEqual(kwargs["websocket_path"], "/")
        self.assertIs(kwargs["tls_context"], tls)
        self.assertFalse(kwargs["tls_insecure"])
        self.assertEqual(kwargs["username"], "fake-user")
        self.assertEqual(kwargs["password"], "fake-password")
        self.assertTrue(kwargs["clean_session"])
        self.assertEqual(kwargs["keepalive"], 15)
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(kwargs["protocol"], aiomqtt.ProtocolVersion.V311)
        self.assertLessEqual(len(kwargs["identifier"]), 23)

    async def test_each_configured_environment_uses_its_own_broker_profile(self):
        for profile in environment.PROFILES.values():
            with self.subTest(profile=profile.key):
                account_api = fake_api(profile)
                tls = context()
                connection = mqtt.MqttConnection(account_api, CREDENTIALS, tls)
                with patch.object(aiomqtt, "Client") as factory:
                    connection._client(CREDENTIALS)
                kwargs = factory.call_args.kwargs
                self.assertEqual(kwargs["hostname"], profile.hostname)
                self.assertEqual(kwargs["port"], profile.mqtt_port)
                self.assertEqual(kwargs["transport"], profile.mqtt_transport)
                self.assertEqual(kwargs["websocket_path"], profile.mqtt_websocket_path)
                self.assertIs(kwargs["tls_context"], tls)
                self.assertFalse(kwargs["tls_insecure"])

    async def test_tcp_transport_uses_same_tls_validation(self):
        account_api = fake_api(environment.EnvironmentProfile(
            "production", "Production", "other.example.invalid", "fake-key",
            mqtt_port=12345, mqtt_transport="tcp",
        ))
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, context())
        with patch.object(aiomqtt, "Client") as factory:
            connection._client(CREDENTIALS)
        self.assertEqual(factory.call_args.kwargs["transport"], "tcp")
        self.assertTrue(factory.call_args.kwargs["tls_context"].check_hostname)

    async def test_client_ids_unique(self):
        a = mqtt.MqttConnection(fake_api(), CREDENTIALS, context())
        b = mqtt.MqttConnection(fake_api(), CREDENTIALS, context())
        self.assertNotEqual(a._identifier, b._identifier)

    async def test_insecure_tls_rejected(self):
        insecure = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        insecure.check_hostname = False
        insecure.verify_mode = ssl.CERT_NONE
        with self.assertRaises(mqtt.MqttConnectionError):
            mqtt.MqttConnection(fake_api(), CREDENTIALS, insecure)

    async def test_missing_port_rejected(self):
        profile = environment.EnvironmentProfile(
            "fixture-a", "Fixture A", "example.invalid", "fake-key"
        )
        with self.assertRaises(mqtt.MqttConnectionError):
            mqtt.MqttConnection(fake_api(profile), CREDENTIALS, context())

    async def test_invalid_port_or_websocket_path_rejected(self):
        for port, path in [(0, "/"), (65536, "/"), (9883, None), (9883, "mqtt")]:
            with self.subTest(port=port, path=path):
                profile = environment.EnvironmentProfile(
                    "fixture-a", "Fixture A", "example.invalid", "fake-key",
                    mqtt_port=port, mqtt_transport="websockets", mqtt_websocket_path=path,
                )
                with self.assertRaises(mqtt.MqttConnectionError):
                    mqtt.MqttConnection(fake_api(profile), CREDENTIALS, context())

    async def test_ambiguous_credentials_rejected(self):
        connection = mqtt.MqttConnection(fake_api(), CREDENTIALS * 2, context())
        with self.assertRaises(mqtt.MqttConnectionError):
            await connection.async_start(asyncio.create_task)
        self.assertFalse(connection.connected)
        self.assertIsNone(connection._task)

    async def test_initial_broker_rejection_fails_setup_without_exception_details(self):
        connection = mqtt.MqttConnection(fake_api(), CREDENTIALS, context())
        with patch.object(aiomqtt, "Client") as factory:
            factory.return_value.__aenter__.side_effect = aiomqtt.MqttError("fake-private-data")
            with self.assertRaises(mqtt.MqttConnectionError) as err:
                await connection.async_start(asyncio.create_task)
            self.assertNotIn("fake-private-data", str(err.exception))
        self.assertFalse(connection.connected)
        self.assertIsNone(connection._task)

    async def test_stop_during_reconnect_backoff(self):
        account_api = fake_api()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, context())
        with patch.object(aiomqtt, "Client") as factory:
            broker_client = factory.return_value.__aenter__.return_value
            async def fail():
                raise aiomqtt.MqttError("fake-private-data")
                yield  # async iterator
            broker_client.messages = fail()
            with self.assertLogs(mqtt.__name__, level="WARNING"):
                await connection.async_start(asyncio.create_task)
                async def wait_disconnected():
                    while connection.connected:
                        await asyncio.sleep(0.005)
                await asyncio.wait_for(wait_disconnected(), timeout=0.5)
                await asyncio.wait_for(connection.async_stop(), timeout=0.5)
            self.assertFalse(connection.connected)
            account_api.get_mqtt_credentials.assert_not_awaited()

    async def test_restore_auth_failure_requests_reauth(self):
        account_api = fake_api()
        account_api.get_mqtt_credentials.side_effect = auth.InvalidAuth("fake-private-data")
        callback = MagicMock()
        connection = mqtt.MqttConnection(
            account_api, CREDENTIALS, context(), on_auth_failed=callback
        )
        with patch.object(aiomqtt, "Client") as factory:
            broker_client = factory.return_value.__aenter__.return_value
            async def fail():
                raise aiomqtt.MqttError("fake-private-data")
                yield  # async iterator
            broker_client.messages = fail()
            with self.assertLogs(mqtt.__name__, level="WARNING") as logs:
                await connection.async_start(asyncio.create_task)
                await asyncio.wait_for(connection._task, timeout=3)
                callback.assert_called_once()
                self.assertNotIn("fake-private-data", "\n".join(logs.output))
        await connection.async_stop()
        self.assertFalse(connection.connected)


class LoopbackWssTests(unittest.IsolatedAsyncioTestCase):
    """Real aiomqtt over a local TLS WebSocket; no external service traffic."""

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.cert = Path(temp.name) / "cert.pem"
        key = Path(temp.name) / "key.pem"
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-days", "1", "-subj", "/CN=localhost",
                "-addext", "subjectAltName=DNS:localhost",
                "-keyout", str(key), "-out", str(cls.cert),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.server_tls.load_cert_chain(cls.cert, key)

    async def asyncSetUp(self):
        self.sockets = []
        self.packet_types = []
        self.second_connection = asyncio.Event()
        self.subscriptions = []
        self.commands = []
        self.suback_result = 1
        self.drop_puback = False
        self.drop_pingresp = False
        app = web.Application()
        app.router.add_get("/", self._broker)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=self.server_tls)
        await site.start()
        self.profile = environment.EnvironmentProfile(
            "fixture-a", "Fixture A", "localhost", "fake-key",
            mqtt_port=runner.addresses[0][1], mqtt_transport="websockets",
            mqtt_websocket_path="/", mqtt_root_topic="root",
        )

    async def _broker(self, request):
        ws = web.WebSocketResponse(protocols=("mqtt",))
        await ws.prepare(request)
        msg = await ws.receive()
        if msg.type != WSMsgType.BINARY or msg.data[0] >> 4 != 1:
            await ws.close()
            return ws
        # Acknowledge CONNECT and record packet types only, never payloads.
        self.packet_types.append(1)
        self.sockets.append(ws)
        first_session = len(self.sockets) == 1
        await ws.send_bytes(b"\x20\x02\x00\x00")
        if len(self.sockets) >= 2:
            self.second_connection.set()
        async for message in ws:
            if message.type == WSMsgType.BINARY:
                packet_type = message.data[0] >> 4
                self.packet_types.append(packet_type)
                if packet_type == 8:
                    packet = message.data
                    self.subscriptions.append(packet[6:-1].decode())
                    await ws.send_bytes(b"\x90\x03" + packet[2:4] + bytes([self.suback_result]))
                elif packet_type == 3:
                    packet = message.data
                    size = int.from_bytes(packet[2:4], "big")
                    topic = packet[4:4+size].decode()
                    packet_id = packet[4+size:6+size]
                    self.commands.append((topic, packet[6+size:], packet[0] & 15))
                    if not (first_session and self.drop_puback):
                        await ws.send_bytes(b"\x40\x02" + packet_id)
                elif packet_type == 12:
                    if not (first_session and self.drop_pingresp):
                        await ws.send_bytes(b"\xd0\x00")
                elif packet_type == 14:
                    break
        await ws.close()
        return ws

    async def test_connection_and_reconnection_with_verified_wss(self):
        account_api = fake_api(self.profile)
        tls = ssl.create_default_context(cafile=str(self.cert))
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, tls)
        self.addAsyncCleanup(connection.async_stop)
        await asyncio.wait_for(connection.async_start(asyncio.create_task), 10)
        self.assertTrue(connection.connected)
        self.assertEqual(len(self.sockets), 1)
        await self.sockets[0].close()
        await asyncio.wait_for(self.second_connection.wait(), 10)
        for _ in range(100):
            if connection.connected:
                break
            await asyncio.sleep(0.01)
        self.assertTrue(connection.connected)
        account_api.get_mqtt_credentials.assert_awaited_once()
        await connection.async_stop()
        self.assertFalse(connection.connected)
        # MQTT packet types 3 and 8 are PUBLISH and SUBSCRIBE.
        self.assertNotIn(3, self.packet_types)
        self.assertNotIn(8, self.packet_types)
        self.assertEqual(self.packet_types.count(1), 2)

    async def _push(self, topic, payload, retain=False):
        topic_bytes = topic.encode()
        body = len(topic_bytes).to_bytes(2, "big") + topic_bytes + payload
        self.assertLess(len(body), 128)
        await self.sockets[-1].send_bytes(bytes([0x30 | int(retain), len(body)]) + body)

    async def _wait_until(self, predicate):
        async def watch():
            while not predicate():
                await asyncio.sleep(0.01)
        await asyncio.wait_for(watch(), timeout=5)

    async def test_mpc_independent_dimmer_and_relay_commands(self):
        account_api = fake_api(self.profile)
        account_api.get_nodes.return_value = (
            api.Node(123, "Combined MPC", 13, {"state": True, "level": 35}, True, 3),
            api.Node(124, "Dimmer MPC", 13, {"level": 20}, True, 2),
        )
        devices = store.DeviceStore()
        tls = ssl.create_default_context(cafile=str(self.cert))
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, tls, devices=devices)
        self.addAsyncCleanup(connection.async_stop)
        await asyncio.wait_for(connection.async_start(asyncio.create_task), 10)
        # Independent controls can be sent while another awaits its report.
        level = asyncio.create_task(connection.async_set_attribute(123, "level", 0))
        await self._wait_until(lambda: len(self.commands) == 1)
        relay = asyncio.create_task(connection.async_set_attribute(123, "state", False))
        await self._wait_until(lambda: len(self.commands) == 2)
        other = asyncio.create_task(connection.async_set_attribute(124, "level", 100))
        await self._wait_until(lambda: len(self.commands) == 3)
        with self.assertRaises(mqtt.MqttConnectionError):
            await connection.async_set_attribute(124, "state", True)
        self.assertEqual(self.commands, [
            ("root/c2s/fake-user/node/123/set", b'{"level":0}', 2),
            ("root/c2s/fake-user/node/123/set", b'{"state":0}', 2),
            ("root/c2s/fake-user/node/124/set", b'{"level":100}', 2),
        ])
        self.assertEqual(devices.node(123).value("level"), 35)
        self.assertTrue(devices.node(123).value("state"))
        self.assertFalse(level.done())
        await self._push("root/s2c/fake-user/node", b'{"group":[{"id":123,"level":0}]}')
        await asyncio.wait_for(level, 2)
        self.assertTrue(devices.node(123).value("state"))
        self.assertFalse(relay.done())
        await self._push("root/s2c/fake-user/node", b'{"group":[{"id":123,"state":0}]}')
        await asyncio.wait_for(relay, 2)
        await self._push("root/s2c/fake-user/node", b'{"group":[{"id":124,"level":100}]}')
        await asyncio.wait_for(other, 2)
        self.assertEqual(devices.node(123).value("level"), 0)
        self.assertEqual(connection._pending_reports, {})

    async def test_switch_subscription_publish_update_and_reconnect(self):
        account_api = fake_api(self.profile)
        tls = ssl.create_default_context(cafile=str(self.cert))
        switches = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, tls, devices=switches)
        self.addAsyncCleanup(connection.async_stop)
        await asyncio.wait_for(connection.async_start(asyncio.create_task), 10)
        topic = "root/s2c/fake-user/node"
        self.assertEqual(self.subscriptions, [topic])
        self.assertTrue(switches.available(123))
        self.assertFalse(switches.node(123).value("state"))
        # Never publish to an offline, unknown or invalid device.
        for node_id in (124, 999, True):
            with self.assertRaises(mqtt.MqttConnectionError):
                await connection.async_set_attribute(node_id, "state", True)
        # An authorized device does not imply authorization for arbitrary fields.
        for field, value, nodetype in (("brightness", 33, 1), ("state", 1, 1), ("state", True, 13)):
            with self.assertRaises(mqtt.MqttConnectionError):
                await connection.async_set_attribute(123, field, value, nodetype=nodetype)
        self.assertEqual(self.commands, [])
        command = asyncio.create_task(connection.async_set_attribute(123, "state", True))
        await self._wait_until(lambda: len(self.commands) == 1)
        self.assertEqual(self.commands, [("root/c2s/fake-user/node/123/set", b'{"state":1}', 2)])
        self.assertFalse(switches.node(123).value("state"))  # PUBACK is not device confirmation.
        payload = b'{"group":[{"id":123,"state":1,"status":1}]}'
        await self._push("root/s2c/other-user/node", payload)
        await self._push(topic, payload, retain=True)
        await asyncio.sleep(0.05)
        self.assertFalse(switches.node(123).value("state"))
        self.assertFalse(command.done())
        await self._push(topic, payload)
        await asyncio.wait_for(command, 2)
        self.assertTrue(switches.node(123).value("state"))
        await self.sockets[-1].close()
        await self._wait_until(lambda: not switches.available(123))
        with self.assertRaises(mqtt.MqttConnectionError):
            await connection.async_set_attribute(123, "state", False)
        account_api.get_mqtt_credentials.return_value = (api.MqttCredentials("new-user", "fake-password"),)
        await self._wait_until(lambda: connection.connected)
        self.assertEqual(self.subscriptions, [topic, "root/s2c/new-user/node"])
        self.assertTrue(switches.available(123))
        self.assertFalse(switches.node(123).value("state"))
        self.assertEqual(account_api.get_nodes.await_count, 2)
        await connection.async_set_attribute(123, "state", False)
        self.assertEqual(self.commands[-1], ("root/c2s/new-user/node/123/set", b'{"state":0}', 2))
        await connection.async_stop()
        self.assertFalse(switches.available(123))

    async def _start_with_devices(self, account_api):
        devices = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=devices)
        self.addAsyncCleanup(connection.async_stop)
        await asyncio.wait_for(connection.async_start(asyncio.create_task), 10)
        return connection, devices

    async def test_missing_puback_invalidates_session_and_recovers_without_replay(self):
        self.drop_puback = True
        account_api = fake_api(self.profile)
        with patch.object(mqtt, "_MQTT_TIMEOUT", 1):
            connection, devices = await self._start_with_devices(account_api)
            with self.assertLogs(mqtt.__name__, level="WARNING") as logs:
                with self.assertRaisesRegex(mqtt.MqttConnectionError, "confirmed by broker"):
                    await asyncio.wait_for(connection.async_set_attribute(123, "state", True), 4)
                self.assertFalse(connection.connected)
                self.assertFalse(devices.available(123))
                self.assertFalse(devices.node(123).value("state"))
                with self.assertRaises(mqtt.MqttConnectionError):
                    await connection.async_set_attribute(123, "state", True)
                await self._wait_until(lambda: connection.connected)
            self.assertIn("acknowledgment unavailable", str(logs.output))
            self.assertNotIn("fake-user", str(logs.output))
            self.assertNotIn("fake-password", str(logs.output))
            self.assertTrue(devices.available(123))
            self.assertEqual(account_api.get_nodes.await_count, 2)
            self.assertEqual(len(self.commands), 1)
            # A fresh explicit command may be sent only after the new discovery.
            command = asyncio.create_task(connection.async_set_attribute(123, "state", True))
            await self._wait_until(lambda: len(self.commands) == 2)
            await self._push("root/s2c/fake-user/node", b'{"group":[{"id":123,"state":1}]}')
            await asyncio.wait_for(command, 2)

    async def test_silent_broker_detected_by_keepalive(self):
        self.drop_pingresp = True
        account_api = fake_api(self.profile)
        with patch.object(mqtt, "_KEEPALIVE", 1):
            connection, devices = await self._start_with_devices(account_api)
            states = []
            unsubscribe = devices.listen(123, lambda: states.append(devices.available(123)))
            try:
                await asyncio.wait_for(self.second_connection.wait(), 10)
                await self._wait_until(lambda: devices.available(123))
            finally:
                unsubscribe()
            self.assertIn(False, states)
            self.assertIn(12, self.packet_types)
            self.assertEqual(self.commands, [])
            self.assertTrue(connection.connected)

    async def test_missing_state_report_requests_refresh_without_reconnecting_or_replaying(self):
        account_api = fake_api(self.profile)
        connection, devices = await self._start_with_devices(account_api)
        # Simulate a change visible in REST but a missed push update.
        account_api.get_nodes.return_value = (switch_node(123, "Test switch", 1, True, True),)
        with patch.object(mqtt, "_REPORT_TIMEOUT", 0.1):
            with self.assertLogs(mqtt.__name__, level="WARNING") as logs:
                with self.assertRaisesRegex(mqtt.MqttConnectionError, "state was not reported"):
                    await connection.async_set_attribute(123, "state", True)
                self.assertTrue(connection.connected)
                await self._wait_until(lambda: devices.node(123).value("state") is True)
            self.assertIn("refreshing state", str(logs.output))
            self.assertNotIn("fake-user", str(logs.output))
        self.assertEqual(account_api.get_nodes.await_count, 2)
        self.assertEqual(len(self.sockets), 1)
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(connection._pending_reports, {})

    async def test_repeated_missing_reports_have_rate_limited_refresh(self):
        account_api = fake_api(self.profile)
        connection, devices = await self._start_with_devices(account_api)
        with patch.object(mqtt, "_REPORT_TIMEOUT", 0.05), patch.object(mqtt, "_MIN_REFRESH_INTERVAL", 1):
            with self.assertLogs(mqtt.__name__, level="WARNING"):
                with self.assertRaises(mqtt.MqttConnectionError):
                    await connection.async_set_attribute(123, "state", True)
                await self._wait_until(lambda: account_api.get_nodes.await_count == 2)
                with self.assertRaises(mqtt.MqttConnectionError):
                    await connection.async_set_attribute(123, "state", True)
                self.assertEqual(account_api.get_nodes.await_count, 2)
                await self._wait_until(lambda: account_api.get_nodes.await_count == 3)
        self.assertEqual(len(self.commands), 2)  # Only the two explicit commands.
        self.assertFalse(devices.node(123).value("state"))
        self.assertTrue(connection.connected)

    async def test_newer_command_supersedes_only_same_control(self):
        account_api = fake_api(self.profile)
        connection, devices = await self._start_with_devices(account_api)
        first = asyncio.create_task(connection.async_set_attribute(123, "state", True))
        await self._wait_until(lambda: len(self.commands) == 1)
        # Already reported off: no new update is required for this request.
        await asyncio.wait_for(connection.async_set_attribute(123, "state", False), 2)
        await asyncio.wait_for(first, 2)
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(connection._pending_reports, {})
        self.assertEqual(account_api.get_nodes.await_count, 1)
        self.assertFalse(devices.node(123).value("state"))

    async def test_disconnect_while_waiting_for_report_aborts_command(self):
        account_api = fake_api(self.profile)
        connection, devices = await self._start_with_devices(account_api)
        command = asyncio.create_task(connection.async_set_attribute(123, "state", True))
        await self._wait_until(lambda: len(self.commands) == 1)
        await asyncio.sleep(0.05)  # Allow PUBACK to be processed.
        self.assertFalse(command.done())
        await self.sockets[0].close()
        with self.assertRaisesRegex(mqtt.MqttConnectionError, "outcome unknown"):
            await asyncio.wait_for(command, 2)
        self.assertFalse(devices.available(123))
        await self._wait_until(lambda: devices.available(123))
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(connection._pending_reports, {})

    async def test_device_offline_while_waiting_does_not_disconnect_account(self):
        account_api = fake_api(self.profile)
        connection, devices = await self._start_with_devices(account_api)
        command = asyncio.create_task(connection.async_set_attribute(123, "state", True))
        await self._wait_until(lambda: len(self.commands) == 1)
        await self._push("root/s2c/fake-user/node", b'{"group":[{"id":123,"status":2}]}')
        with self.assertRaisesRegex(mqtt.MqttConnectionError, "outcome unknown"):
            await asyncio.wait_for(command, 2)
        self.assertFalse(devices.available(123))
        self.assertTrue(connection.connected)
        self.assertEqual(len(self.sockets), 1)
        self.assertEqual(len(self.commands), 1)

    async def test_cancelled_observation_removes_listener_and_pending_command(self):
        account_api = fake_api(self.profile)
        connection, devices = await self._start_with_devices(account_api)
        command = asyncio.create_task(connection.async_set_attribute(123, "state", True))
        await self._wait_until(lambda: bool(devices._listeners))
        command.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await command
        self.assertEqual(connection._pending_reports, {})
        self.assertEqual(devices._listeners, {})
        self.assertTrue(connection.connected)
        self.assertEqual(len(self.commands), 1)

    async def test_initial_queued_status_update_and_unknown_state_block_commands(self):
        account_api = fake_api(self.profile)
        async def initial_snapshot():
            await self._push("root/s2c/fake-user/node",
                             b'{"group":[{"id":123,"status":2}]}')
            await asyncio.sleep(0.05)
            return (switch_node(123, "First", 1, False, True),
                    switch_node(125, "Unknown", 13, None, True))
        account_api.get_nodes.side_effect = initial_snapshot
        switches = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=switches)
        self.addAsyncCleanup(connection.async_stop)
        await connection.async_start(asyncio.create_task)
        self.assertFalse(switches.available(123))
        self.assertTrue(switches.available(125))
        for node_id in (123, 125):
            with self.assertRaises(mqtt.MqttConnectionError):
                await connection.async_set_attribute(node_id, "state", True)
        self.assertEqual(self.commands, [])

    async def test_periodic_refresh_removes_devices_and_repairs_missed_state(self):
        account_api = fake_api(self.profile)
        switches = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=switches)
        self.addAsyncCleanup(connection.async_stop)
        with patch.object(mqtt, "_RECONCILE_INTERVAL", 0.05):
            await connection.async_start(asyncio.create_task)
            account_api.get_nodes.return_value = (switch_node(124, "Second", 13, True, True),)
            await self._wait_until(lambda: switches.node(123) is None)
            self.assertTrue(switches.available(124))
            self.assertTrue(switches.node(124).value("state"))
            self.assertTrue(connection.connected)
            self.assertEqual(len(self.sockets), 1)
            with self.assertRaises(mqtt.MqttConnectionError):
                await connection.async_set_attribute(123, "state", True)
            self.assertEqual(self.commands, [])
            await connection.async_stop()

    async def test_periodic_refresh_discovers_new_devices_without_reconnecting(self):
        from test_dimmer import mpc

        account_api = fake_api(self.profile)
        with patch.object(mqtt, "_RECONCILE_INTERVAL", 0.05):
            connection, devices = await self._start_with_devices(account_api)
            lights = MagicMock()
            unsubscribe = devices.discover("light", lights)
            self.addCleanup(unsubscribe)
            new = mpc(999, 2, level=40)
            account_api.get_nodes.return_value = (*devices.nodes, new)
            await self._wait_until(lambda: lights.called)
            lights.assert_called_once_with((new,))
            self.assertTrue(devices.available(999))
            self.assertTrue(connection.connected)
            self.assertEqual(len(self.sockets), 1)
            self.assertEqual(self.commands, [])

    async def test_periodic_auth_rejection_disables_commands_and_requests_reauth(self):
        account_api = fake_api(self.profile)
        switches = store.DeviceStore()
        reauth = MagicMock()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=switches,
            on_auth_failed=reauth)
        self.addAsyncCleanup(connection.async_stop)
        with patch.object(mqtt, "_RECONCILE_INTERVAL", 0.05):
            await connection.async_start(asyncio.create_task)
            account_api.get_nodes.side_effect = auth.InvalidAuth("fake-private-data")
            with self.assertLogs(mqtt.__name__, level="WARNING") as logs:
                await asyncio.wait_for(connection._task, timeout=3)
            reauth.assert_called_once()
            self.assertFalse(switches.available(123))
            self.assertNotIn("fake-private-data", str(logs.output))
            with self.assertRaises(mqtt.MqttConnectionError):
                await connection.async_set_attribute(123, "state", True)
            self.assertEqual(self.commands, [])

    async def test_periodic_temporary_failure_disables_and_recovers(self):
        account_api = fake_api(self.profile)
        switches = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=switches)
        self.addAsyncCleanup(connection.async_stop)
        with patch.object(mqtt, "_RECONCILE_INTERVAL", 0.05):
            await connection.async_start(asyncio.create_task)
            account_api.get_nodes.side_effect = auth.CannotConnect("fake-private-data")
            await self._wait_until(lambda: not switches.available(123))
            with self.assertRaises(mqtt.MqttConnectionError):
                await connection.async_set_attribute(123, "state", True)
            account_api.get_nodes.side_effect = None
            await self._wait_until(lambda: switches.available(123))
            self.assertEqual(len(self.sockets), 2)
            self.assertEqual(self.commands, [])
            await connection.async_stop()

    async def test_queued_command_does_not_cross_session(self):
        account_api = fake_api(self.profile)
        switches = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=switches)
        self.addAsyncCleanup(connection.async_stop)
        await connection.async_start(asyncio.create_task)
        await connection._publish_lock.acquire()
        command = asyncio.create_task(connection.async_set_attribute(123, "state", True))
        await asyncio.sleep(0)
        try:
            await self.sockets[0].close()
            await self._wait_until(lambda: not switches.available(123))
            await self._wait_until(lambda: switches.available(123))
        finally:
            connection._publish_lock.release()
        with self.assertRaises(mqtt.MqttConnectionError):
            await command
        self.assertEqual(self.commands, [])

    async def test_initial_authorization_failure_requests_authentication_not_retry(self):
        account_api = fake_api(self.profile)
        account_api.get_nodes.side_effect = auth.InvalidAuth("fake-private-data")
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=store.DeviceStore())
        self.addAsyncCleanup(connection.async_stop)
        with self.assertRaises(auth.InvalidAuth) as error:
            await connection.async_start(asyncio.create_task)
        self.assertNotIn("fake-private-data", str(error.exception))
        self.assertFalse(connection.connected)

    async def test_subscription_rejection_does_not_enable_controls(self):
        self.suback_result = 128
        account_api = fake_api(self.profile)
        switches = store.DeviceStore()
        connection = mqtt.MqttConnection(account_api, CREDENTIALS,
            ssl.create_default_context(cafile=str(self.cert)), devices=switches)
        self.addAsyncCleanup(connection.async_stop)
        with self.assertRaises(mqtt.MqttConnectionError):
            await asyncio.wait_for(connection.async_start(asyncio.create_task), 10)
        self.assertFalse(connection.connected)
        self.assertFalse(switches.available(123))
        account_api.get_nodes.assert_not_awaited()

    async def test_untrusted_certificate_rejected(self):
        account_api = fake_api(self.profile)
        connection = mqtt.MqttConnection(account_api, CREDENTIALS, context())
        self.addAsyncCleanup(connection.async_stop)
        with self.assertRaises(mqtt.MqttConnectionError):
            await asyncio.wait_for(connection.async_start(asyncio.create_task), 10)
        self.assertFalse(connection.connected)
        self.assertEqual(self.packet_types, [])
