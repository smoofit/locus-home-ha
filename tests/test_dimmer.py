"""Synthetic MPC modes, independent commands and brightness conversion."""

import json
import unittest

from test_client import api, response, MagicMock, FIXTURE_A
from test_switch import mapping, protocol, store


def mpc(node_id, mode, state=0, level=0, online=True):
    profile = mapping.profile_for(mapping.MPC, mode)
    return api.Node(
        node_id, "MPC", mapping.MPC,
        profile.snapshot({"state": state, "level": level}), online, mode,
    )


class DimmerContractTests(unittest.TestCase):
    def test_load_types_and_platforms(self):
        for config, platforms in (
            (2, {"light"}), (3, {"light", "switch"}), (4, {"switch"}),
            (9, set()), (0, set()), (15, set()), (None, set()),
            (True, set()), ("3", set()), (-1, set()),
        ):
            with self.subTest(config=config):
                mode = mapping.load_type(config)
                self.assertEqual(mapping.profile_for(13, mode).platforms, platforms)
        self.assertEqual(mapping.load_type(0x103), 3)
        self.assertEqual(mapping.supported_platforms(), {"switch", "light"})

    def test_roundtrip_and_conversion_boundaries(self):
        for level in range(101):
            brightness = mapping.level_to_brightness(level)
            self.assertEqual(mapping.brightness_to_level(brightness), level)
        self.assertEqual(mapping.brightness_to_level(1), 1)
        self.assertEqual(mapping.brightness_to_level(0), 0)
        self.assertEqual(mapping.brightness_to_level(255), 100)
        self.assertEqual(mapping.brightness_to_level(128), 50)
        for bad in (True, None, "20", 2.5, -1, 101, {}):
            self.assertIsNone(mapping.dimmer_level(bad))
            with self.assertRaises(ValueError):
                mapping.encode_level(bad)
        for bad in (True, None, -1, 256, "1", 1.5):
            with self.assertRaises(ValueError):
                mapping.brightness_to_level(bad)

    def test_discovery_and_command_isolation(self):
        devices = store.DeviceStore()
        devices.set_snapshot((mpc(1, 2), mpc(2, 3, 1, 40),
                              mpc(3, 4), mpc(4, 9), mpc(5, None)))
        devices.set_connected(True)
        self.assertEqual([n.id for n in devices.for_platform("switch")], [2, 3])
        self.assertEqual([n.id for n in devices.for_platform("light")], [1, 2])
        for node_id, field, value in ((1, "state", True), (3, "level", 10),
                                      (4, "state", True), (4, "level", 10),
                                      (5, "state", True), (5, "level", 10),
                                      (2, "config", 4), (6, "level", 20)):
            with self.assertRaises(ValueError):
                devices.encode_command(node_id, field, value)
        for level in (0, 1, 100):
            value = devices.encode_command(2, "level", level, nodetype=13)
            _, payload = protocol.node_command("root", "fake", 2, "level", value)
            self.assertEqual(json.loads(payload), {"level": level})
        self.assertEqual(devices.node(2).value("level"), 40)
        self.assertTrue(devices.node(2).value("state"))
        devices.receive(b'{"group":[{"id":2,"level":0}]}')
        self.assertEqual(devices.node(2).value("level"), 0)
        self.assertTrue(devices.node(2).value("state"))
        devices.receive(b'{"group":[{"id":2,"state":0}]}')
        self.assertEqual(devices.node(2).value("level"), 0)
        self.assertFalse(devices.node(2).value("state"))
        devices.receive(b'{"group":[{"id":1,"state":1},{"id":3,"level":20}]}')
        self.assertIsNone(devices.node(1).value("state"))
        self.assertIsNone(devices.node(3).value("level"))

    def test_mode_change_blocks_commands_and_preserves_concurrent_config(self):
        devices = store.DeviceStore()
        devices.set_snapshot((mpc(1, 3, 1, 50),))
        devices.set_connected(True)
        devices.begin_refresh()
        devices.receive(b'{"group":[{"id":1,"config":2,"level":25}]}')
        self.assertFalse(devices.node(1).supports("switch"))
        with self.assertRaises(ValueError):
            devices.encode_command(1, "state", True)
        devices.set_snapshot((mpc(1, 3, 1, 50),))
        self.assertEqual(devices.node(1).mode, 2)
        self.assertEqual(devices.node(1).value("level"), 25)
        self.assertIsNone(devices.node(1).value("state"))
        devices.receive(b'{"group":[{"id":1,"config":9}]}')
        self.assertEqual(devices.for_platform("light"), ())
        with self.assertRaises(ValueError):
            devices.encode_command(1, "level", 10)

    def test_rest_mode_change_does_not_merge_old_mode_updates(self):
        devices = store.DeviceStore()
        devices.set_snapshot((mpc(1, 2, level=50),))
        devices.set_connected(True)
        devices.begin_refresh()
        devices.receive(b'{"group":[{"id":1,"level":25}]}')
        devices.set_snapshot((mpc(1, 4, state=1),))
        self.assertIsNone(devices.node(1).value("level"))
        self.assertTrue(devices.node(1).value("state"))
        devices.receive(b'{"group":[{"id":1,"config":"bad","state":1}]}')
        self.assertEqual(devices.for_platform("switch"), ())

    def test_offline_invalid_and_missing_levels_are_not_writable(self):
        devices = store.DeviceStore()
        devices.set_snapshot((mpc(1, 3, 1, 20),))
        devices.set_connected(True)
        devices.receive(b'{"group":[{"id":1,"status":0}]}')
        with self.assertRaises(ValueError):
            devices.encode_command(1, "level", 0)
        devices.receive(b'{"group":[{"id":1,"status":1,"state":1}]}')
        with self.assertRaises(ValueError):
            devices.encode_command(1, "level", 0)
        devices.receive(b'{"group":[{"id":1,"level":101}]}')
        self.assertIsNone(devices.node(1).value("level"))
        self.assertEqual(devices.encode_command(1, "state", False), 0)
        devices.receive(b'{"group":[{"id":1,"level":0}]}')
        self.assertEqual(devices.encode_command(1, "level", 20), 20)
        devices.set_connected(False)
        with self.assertRaises(ValueError):
            devices.encode_command(1, "level", 20)


class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_rest_mode_selects_and_retains_only_supported_fields(self):
        session = MagicMock()
        tokens = MagicMock()
        from unittest.mock import AsyncMock
        tokens.id_token = AsyncMock(return_value="fake-token")
        tokens.profile = FIXTURE_A
        session.get.return_value = response(payload=[
            {"id": i, "name": "MPC", "nodetype": 13,
             "data": {"config": mode, "state": 1, "level": 45, "status": 1}}
            for i, mode in enumerate((2, 3, 4, 9, None), 1)
        ])
        nodes = await api.LocusHomeApi(session, tokens).get_nodes()
        self.assertEqual([dict(node.attributes) for node in nodes], [
            {"level": 45}, {"state": True, "level": 45},
            {"state": True}, {}, {},
        ])
        self.assertEqual([node.mode for node in nodes], [2, 3, 4, 9, None])
