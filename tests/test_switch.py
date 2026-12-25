"""Synthetic switch protocol, state and authorization tests."""

import importlib
import unittest
from unittest.mock import MagicMock, patch

from test_client import api, switch_node

protocol = importlib.import_module("_locus_client_test.protocol")
store = importlib.import_module("_locus_client_test.device_store")
mapping = importlib.import_module("_locus_client_test.device_mapping")


class ProtocolTests(unittest.TestCase):
    def test_strict_states_and_status(self):
        for value in (None, True, "1", -1, 2, 1.0, {}, []):
            self.assertIsNone(mapping.switch_state(value))
            self.assertFalse(mapping.online_status(value))
        self.assertIs(mapping.switch_state(1), True)
        self.assertIs(mapping.switch_state(0), False)
        self.assertTrue(mapping.online_status(1))
        for status in (0, 2, 3):
            self.assertFalse(mapping.online_status(status))

    def test_exact_topic_and_command(self):
        self.assertEqual(protocol.update_topic("root", "fake-user"), "root/s2c/fake-user/node")
        for state, payload in ((True, '{"state":1}'), (False, '{"state":0}')):
            self.assertEqual(protocol.node_command("root", "fake-user", 123, "state", mapping.encode_switch(state)), (
                "root/c2s/fake-user/node/123/set", payload))

    def test_topic_injection_and_invalid_command_are_rejected(self):
        for value in ("", "user/#", "+", "user\x00", "user/name"):
            with self.assertRaises(ValueError):
                protocol.update_topic("root", value)
        for node_id, state in ((-1, True), (True, True), (1, 1), ("1", False)):
            with self.assertRaises(ValueError):
                protocol.node_command("root", "fake-user", node_id, "state", mapping.encode_switch(state))

    def test_malformed_payloads_ignored(self):
        for payload in (b"", b"{", b"[]", b"null", b"\xff", b"{}", b'{"x":1}',
                        b'{"x":[null, {"id":true,"state":1}]}', b"x" * (1024*1024+1)):
            self.assertEqual(protocol.parse_updates(payload), ())


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.switches = store.DeviceStore()
        self.switches.set_snapshot((
            switch_node(123, "First", 1, False, True),
            switch_node(234, "Second", 13, True, False),
            switch_node(345, "Unsupported", 99, True, True),
        ))
        self.switches.set_connected(True)

    def test_discovery_only_supported_devices(self):
        self.assertEqual([n.id for n in self.switches.nodes], [123, 234])
        self.assertTrue(self.switches.available(123))
        self.assertFalse(self.switches.available(234))
        self.assertFalse(self.switches.available(345))

    def test_push_only_updates_matched_existing_nodes(self):
        callback = MagicMock()
        self.switches.listen(123, callback)
        self.switches.receive(b'{"group":[{"id":123,"state":1,"status":1},'
                              b'{"id":999,"state":1,"status":1},'
                              b'{"id":345,"state":0,"status":1}]}')
        self.assertTrue(self.switches.node(123).value("state"))
        self.assertIsNone(self.switches.node(999))
        self.assertIsNone(self.switches.node(345))
        callback.assert_called_once()
        self.switches.receive(b'{"group":[{"id":123,"state":1,"status":1}]}')
        callback.assert_called_once()

    def test_offline_and_unknown_state(self):
        self.switches.receive(b'{"group":[{"id":123,"status":2}]}')
        self.assertFalse(self.switches.available(123))
        self.switches.receive(b'{"group":[{"id":123,"status":1}]}')
        self.assertTrue(self.switches.available(123))
        self.assertIsNone(self.switches.node(123).value("state"))
        with self.assertRaises(ValueError):
            self.switches.encode_command(123, "state", True)
        self.switches.receive(b'{"group":[{"id":123,"state":1}]}')
        self.assertTrue(self.switches.node(123).value("state"))
        self.assertEqual(self.switches.encode_command(123, "state", True), 1)
        self.switches.receive(b'{"group":[{"id":123,"state":"0"}]}')
        self.assertIsNone(self.switches.node(123).value("state"))

    def test_reconciliation_preserves_concurrent_state_but_not_removed_membership(self):
        self.switches.begin_refresh()
        self.switches.receive(b'{"group":[{"id":123,"state":1,"status":1},'
                              b'{"id":234,"state":1,"status":1}]}')
        self.switches.set_snapshot((switch_node(123, "First", 1, False, True),))
        self.assertTrue(self.switches.node(123).value("state"))
        self.assertIsNone(self.switches.node(234))
        self.assertFalse(self.switches.available(234))

    def test_snapshot_can_update_fields_not_sent_in_concurrent_push(self):
        self.switches.begin_refresh()
        self.switches.receive(b'{"group":[{"id":123,"state":1}]}')
        self.switches.set_snapshot((switch_node(123, "First", 1, False, False),))
        self.assertTrue(self.switches.node(123).value("state"))
        self.assertFalse(self.switches.available(123))

    def test_snapshot_and_disconnect(self):
        callback = MagicMock()
        unsubscribe = self.switches.listen(123, callback)
        self.switches.set_connected(False)
        self.assertFalse(self.switches.available(123))
        self.switches.set_snapshot((switch_node(234, "Second", 13, False, True),))
        self.assertIsNone(self.switches.node(123))
        self.switches.set_connected(True)
        self.assertFalse(self.switches.available(123))
        self.assertTrue(self.switches.available(234))
        self.assertEqual(callback.call_count, 3)
        unsubscribe()
        unsubscribe()
        self.switches.set_connected(False)
        self.assertEqual(callback.call_count, 3)


class GenericProfileTests(unittest.TestCase):
    """A synthetic product proves extension without changing the transport."""
    def test_many_attributes_partial_updates_and_command_allowlist(self):
        def number(value):
            return value if type(value) is int and 0 <= value <= 100 else None

        def encode_level(value):
            if number(value) is None:
                raise ValueError("Invalid level")
            return value

        product = mapping.ProductProfile(
            frozenset({"light", "sensor"}),
            {"state": mapping.switch_state, "level": number,
             **{f"reading{i}": number for i in range(200)}},
            {"state": mapping.encode_switch, "level": encode_level},
        )
        with patch.object(mapping, "PRODUCTS", {**mapping.PRODUCTS, 999: product}):
            devices = store.DeviceStore()
            attributes = product.snapshot({"state": 1, "level": 20, "reading1": 40,
                                           "unmapped": "discard"})
            devices.set_snapshot((api.Node(123, "Synthetic", 999, attributes, True),
                                  switch_node(124, "Switch", 1, False, True)))
            devices.set_connected(True)
            self.assertEqual(len(attributes), 202)
            self.assertNotIn("unmapped", attributes)
            self.assertEqual(mapping.supported_platforms(), {"switch", "light", "sensor"})
            self.assertEqual([n.id for n in devices.for_platform("light")], [123])
            self.assertEqual([n.id for n in devices.for_platform("switch")], [124])
            devices.begin_refresh()
            devices.receive(b'{"group":[{"id":123,"nodetype":999,"level":90,"reading2":65,"unmapped":12}]}')
            devices.set_snapshot((api.Node(123, "Synthetic", 999,
                product.snapshot({"state": 1, "level": 20, "reading1": 7}), True),))
            node = devices.node(123)
            self.assertEqual(node.value("level"), 90)
            self.assertEqual(node.value("reading1"), 7)
            self.assertEqual(node.value("reading2"), 65)
            self.assertIsNone(node.value("unmapped"))
            self.assertEqual(devices.encode_command(123, "level", 50, nodetype=999), 50)
            self.assertEqual(node.value("level"), 90)  # command does not change state
            for field, value, nodetype in (("reading1", 1, 999), ("unknown", 1, 999),
                                           ("level", 101, 999), ("level", 5, 1)):
                with self.assertRaises(ValueError):
                    devices.encode_command(123, field, value, nodetype=nodetype)
            devices.receive(b'{"group":[{"id":123,"nodetype":1,"level":1}]}')
            self.assertEqual(devices.node(123).value("level"), 90)
            devices.receive(b'{"group":[{"id":123,"status":2}]}')
            devices.receive(b'{"group":[{"id":123,"status":1}]}')
            self.assertIsNone(devices.node(123).value("level"))
            with self.assertRaises(ValueError):
                devices.encode_command(123, "level", 10)
