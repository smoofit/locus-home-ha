"""Per-account authorized devices, confirmed attributes and update listeners."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from .device_mapping import MPC, Node, Value, load_type, online_status, profile_for
from .protocol import parse_updates


class DeviceStore:
    """State comes only from the service, never from outgoing commands."""

    def __init__(self) -> None:
        self._nodes: dict[int, Node] = {}
        self._connected = False
        self._listeners: dict[int, set[Callable[[], None]]] = {}
        self._discovery_listeners: set[Callable[[], None]] = set()
        self._refresh_changes: dict[int, tuple[bool | None, dict[str, Value], bool, int | None]] | None = None

    @property
    def nodes(self) -> tuple[Node, ...]:
        return tuple(self._nodes.values())

    def for_platform(self, platform: str) -> tuple[Node, ...]:
        return tuple(node for node in self.nodes if node.supports(platform))

    def node(self, node_id: int) -> Node | None:
        return self._nodes.get(node_id)

    def available(self, node_id: int) -> bool:
        node = self.node(node_id)
        return self._connected and node is not None and node.online

    def encode_command(
        self, node_id: int, field: str, value: object, *, nodetype: int | None = None
    ) -> Value:
        """Authorize only known, online devices and explicitly supported commands."""
        if type(node_id) is not int or not self.available(node_id):
            raise ValueError("Device unavailable")
        node = self.node(node_id)
        assert node is not None
        profile = node.profile
        if (
            profile is None or (nodetype is not None and node.nodetype != nodetype)
            or field not in profile.commands or node.value(field) is None
        ):
            raise ValueError("Command unavailable")
        return profile.commands[field](value)

    def set_connected(self, connected: bool) -> None:
        if self._connected != connected:
            self._connected = connected
            for node_id in tuple(self._listeners):
                self._notify(node_id)

    def begin_refresh(self) -> None:
        self._refresh_changes = {}

    def cancel_refresh(self) -> None:
        self._refresh_changes = None

    def set_snapshot(self, nodes: tuple[Node, ...]) -> None:
        """Replace authorized membership; preserve concurrent per-field changes."""
        new_nodes = {node.id: node for node in nodes if node.profile is not None}
        if self._refresh_changes is not None:
            for node_id, (online, attributes, config_seen, mode) in self._refresh_changes.items():
                node, old = new_nodes.get(node_id), self._nodes.get(node_id)
                if node is None or old is None or node.nodetype != old.nodetype:
                    continue
                # A concurrent config report wins over the older REST snapshot.
                # Never carry values across a configuration boundary.
                if config_seen and node.mode != mode:
                    profile = profile_for(node.nodetype, mode)
                    assert profile is not None
                    node = replace(node, mode=mode, attributes=profile.snapshot({}))
                elif not config_seen and node.mode != old.mode:
                    attributes = {}
                profile = node.profile
                assert profile is not None
                new_nodes[node_id] = replace(
                    node, online=node.online if online is None else online,
                    attributes={**node.attributes, **{
                        key: value for key, value in attributes.items() if key in profile.attributes
                    }},
                )
            self.cancel_refresh()
        changed = {i for i in self._nodes.keys() | new_nodes.keys()
                   if self._nodes.get(i) != new_nodes.get(i)}
        old_topology = {(node.id, node.nodetype, node.mode) for node in self.nodes}
        self._nodes = new_nodes
        for node_id in changed:
            self._notify(node_id)
        if old_topology != {(node.id, node.nodetype, node.mode) for node in self.nodes}:
            self._notify_discovery()

    def receive(self, payload: bytes) -> None:
        topology_changed = False
        for update in parse_updates(payload):
            node = self.node(update.node_id)
            if node is None or node.profile is None:
                continue
            fields = update.fields
            # A reported type cannot override account-authorized discovery.
            if "nodetype" in fields and (type(fields["nodetype"]) is not int
                                        or fields["nodetype"] != node.nodetype):
                continue
            config_seen = node.nodetype == MPC and "config" in fields
            mode = load_type(fields["config"]) if config_seen else node.mode
            profile = profile_for(node.nodetype, mode)
            assert profile is not None
            online = online_status(fields["status"]) if "status" in fields else node.online
            changes = profile.changes(fields)
            mode_changed = mode != node.mode
            if online != node.online or mode_changed:
                # A transition invalidates unreported attributes.
                changes = {**{key: None for key in profile.attributes}, **changes}
            if self._refresh_changes is not None:
                previous_online, previous_changes, previous_config, _ = (
                    self._refresh_changes.get(node.id, (None, {}, False, None))
                )
                self._refresh_changes[node.id] = (
                    online if "status" in fields else previous_online,
                    {**({} if mode_changed else previous_changes), **changes},
                    previous_config or config_seen, mode,
                )
            attributes = {} if mode_changed else node.attributes
            new_node = replace(node, mode=mode, online=online, attributes={**attributes, **changes})
            if new_node != node:
                self._nodes[node.id] = new_node
                self._notify(node.id)
                topology_changed |= mode_changed
        if topology_changed:
            self._notify_discovery()

    def discover(
        self, platform: str, add_nodes: Callable[[tuple[Node, ...]], None]
    ) -> Callable[[], None]:
        """Deliver initial and newly supported nodes once per platform setup."""
        known: set[int] = set()

        def scan() -> None:
            new = tuple(node for node in self.for_platform(platform) if node.id not in known)
            if new:
                add_nodes(new)
                # Retain IDs through removals/config changes. Existing entities become
                # unavailable and can recover without losing their registry identity.
                known.update(node.id for node in new)

        self._discovery_listeners.add(scan)
        try:
            scan()
        except BaseException:
            self._discovery_listeners.discard(scan)
            raise

        def unsubscribe() -> None:
            self._discovery_listeners.discard(scan)

        return unsubscribe

    def _notify_discovery(self) -> None:
        for callback in tuple(self._discovery_listeners):
            callback()

    def listen(self, node_id: int, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.setdefault(node_id, set()).add(callback)

        def unsubscribe() -> None:
            listeners = self._listeners.get(node_id)
            if listeners is not None:
                listeners.discard(callback)
                if not listeners:
                    self._listeners.pop(node_id, None)

        return unsubscribe

    def _notify(self, node_id: int) -> None:
        for callback in tuple(self._listeners.get(node_id, ())):
            callback()
