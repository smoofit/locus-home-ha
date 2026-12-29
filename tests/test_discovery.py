"""Dynamic account-scoped discovery and Home Assistant platform wiring."""

import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from test_client import switch_node
from test_dimmer import mpc
from test_switch import store


class DynamicDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.devices = store.DeviceStore()
        self.switches = MagicMock()
        self.lights = MagicMock()
        self.stop_switches = self.devices.discover("switch", self.switches)
        self.stop_lights = self.devices.discover("light", self.lights)

    def test_empty_account_and_new_snapshot_devices(self):
        self.switches.assert_not_called()
        self.lights.assert_not_called()
        relay = switch_node(1, "Relay", 1, False, True)
        dimmer, combined, unused = mpc(2, 2), mpc(3, 3), mpc(4, 9)
        nodes = (relay, dimmer, combined, unused)
        self.devices.set_snapshot(nodes)
        self.switches.assert_called_once_with((relay, combined))
        self.lights.assert_called_once_with((dimmer, combined))
        self.devices.set_snapshot(nodes)
        self.devices.receive(b'{"group":[{"id":2,"level":50}]}')
        self.devices.set_connected(True)
        self.switches.assert_called_once()
        self.lights.assert_called_once()

    def test_new_config_exposes_only_new_platforms(self):
        self.devices.set_snapshot((mpc(1, 4), mpc(2, 9)))
        self.switches.assert_called_once()
        self.lights.assert_not_called()
        self.devices.receive(b'{"group":[{"id":1,"config":3,"level":40},{"id":2,"config":2,"level":20}]}')
        self.assertEqual([node.id for node in self.lights.call_args.args[0]], [1, 2])
        self.switches.assert_called_once()
        self.devices.set_snapshot((mpc(1, 3), mpc(2, 3)))
        self.assertEqual([node.id for node in self.switches.call_args.args[0]], [2])
        self.lights.assert_called_once()
        self.devices.receive(b'{"group":[{"id":1,"config":9},{"id":1,"config":3}]}')
        self.assertEqual(self.switches.call_count, 2)
        self.lights.assert_called_once()

    def test_unknown_push_does_not_add_device_until_authorized_snapshot(self):
        self.devices.receive(b'{"group":[{"id":9,"nodetype":13,"config":3,"state":1,"level":30,"status":1}]}')
        self.assertIsNone(self.devices.node(9))
        self.switches.assert_not_called()
        self.lights.assert_not_called()
        node = mpc(9, 3)
        self.devices.set_snapshot((node,))
        self.switches.assert_called_once_with((node,))
        self.lights.assert_called_once_with((node,))

    def test_offline_removed_and_returning_nodes_do_not_duplicate(self):
        node = mpc(1, 3, online=False)
        self.devices.set_snapshot((node,))
        self.devices.set_connected(True)
        self.assertFalse(self.devices.available(1))
        self.devices.set_snapshot((mpc(1, 3),))
        self.assertTrue(self.devices.available(1))
        self.devices.set_snapshot(())
        self.assertFalse(self.devices.available(1))
        self.devices.set_snapshot((mpc(1, 3),))
        self.assertTrue(self.devices.available(1))
        self.switches.assert_called_once()
        self.lights.assert_called_once()

    def test_initial_snapshot_unsubscribe_and_reload(self):
        self.devices.set_snapshot((mpc(1, 3),))
        self.stop_switches()
        self.stop_lights()
        self.stop_switches()
        nodes = (mpc(1, 3), mpc(2, 3))
        self.devices.set_snapshot(nodes)
        self.switches.assert_called_once()
        self.lights.assert_called_once()
        after_reload = MagicMock()
        self.devices.discover("light", after_reload)
        after_reload.assert_called_once_with(nodes)

    def test_accounts_discover_independently(self):
        other = store.DeviceStore()
        other_lights = MagicMock()
        other.discover("light", other_lights)
        node = mpc(1, 2)
        self.devices.set_snapshot((node,))
        self.lights.assert_called_once_with((node,))
        other_lights.assert_not_called()
        other.set_snapshot((node,))
        other_lights.assert_called_once_with((node,))


class PlatformDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_switch_and_light_setup_add_live_entities_and_unsubscribe(self):
        # Exercise the actual platform setup functions without starting HA.
        from test_client import package

        class Entity:
            pass

        def module(name, **attrs):
            result = types.ModuleType(name)
            result.__dict__.update(attrs)
            return result

        mocks = {
            "homeassistant": module("homeassistant"),
            "homeassistant.components": module("homeassistant.components"),
            "homeassistant.components.switch": module(
                "homeassistant.components.switch", SwitchEntity=Entity),
            "homeassistant.components.light": module(
                "homeassistant.components.light", LightEntity=Entity,
                ColorMode=types.SimpleNamespace(BRIGHTNESS="brightness"),
                ATTR_BRIGHTNESS="brightness"),
            "homeassistant.core": module(
                "homeassistant.core", HomeAssistant=object, callback=lambda fn: fn),
            "homeassistant.exceptions": module(
                "homeassistant.exceptions", HomeAssistantError=RuntimeError),
            "homeassistant.helpers": module("homeassistant.helpers"),
            "homeassistant.helpers.device_registry": module(
                "homeassistant.helpers.device_registry", DeviceInfo=dict),
            "homeassistant.helpers.entity_platform": module(
                "homeassistant.helpers.entity_platform", AddEntitiesCallback=object),
            "_locus_client_test.mqtt_client": module(
                "_locus_client_test.mqtt_client", MqttConnection=object,
                MqttConnectionError=RuntimeError),
        }
        with patch.dict(sys.modules, mocks), patch.object(
            package, "LocusHomeConfigEntry", object, create=True
        ):
            switch = importlib.import_module("_locus_client_test.switch")
            light = importlib.import_module("_locus_client_test.light")
            devices = store.DeviceStore()
            devices.set_snapshot((mpc(1, 4),))
            devices.set_connected(True)
            entry = MagicMock(unique_id="fake-account")
            entry.runtime_data.devices = devices
            add_switches, add_lights = MagicMock(), MagicMock()
            await switch.async_setup_entry(None, entry, add_switches)
            await light.async_setup_entry(None, entry, add_lights)
            relay = add_switches.call_args.args[0][0]
            self.assertEqual(relay._attr_unique_id, "fake-account:1:switch")
            add_lights.assert_not_called()

            devices.set_snapshot((mpc(1, 3, 1, 25), mpc(2, 2, level=50)))
            dimmer, new_device = add_lights.call_args.args[0]
            self.assertEqual(dimmer._attr_unique_id, "fake-account:1:light")
            self.assertEqual(dimmer._attr_device_info["identifiers"],
                             relay._attr_device_info["identifiers"])
            self.assertEqual(new_device._attr_unique_id, "fake-account:2:light")
            self.assertTrue(dimmer.available)
            self.assertTrue(relay.available)
            self.assertEqual(new_device.brightness, 128)
            devices.set_snapshot((mpc(1, 2), mpc(2, 2)))
            self.assertFalse(relay.available)
            self.assertTrue(dimmer.available)
            devices.set_snapshot((mpc(1, 3), mpc(2, 2)))
            self.assertTrue(relay.available)
            add_lights.assert_called_once()
            add_switches.assert_called_once()

            self.assertEqual(entry.async_on_unload.call_count, 2)
            for call in entry.async_on_unload.call_args_list:
                call.args[0]()
            devices.set_snapshot((mpc(3, 3),))
            add_lights.assert_called_once()
            add_switches.assert_called_once()
