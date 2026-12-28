"""Authenticated, TLS-only MQTT connectivity for an account."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from contextlib import suppress
import logging
import ssl
import time
from typing import Any
from uuid import uuid4

import aiomqtt

from .api import AccessDenied, LocusHomeApi, MqttCredentials
from .auth import ClientFailure, InvalidAuth, InvalidResponse
from .protocol import node_command, update_topic
from .device_store import DeviceStore
from .device_mapping import Value

_LOGGER = logging.getLogger(__name__)
# Never allow a transport library to log credentials or messages.
_TRANSPORT_LOGGER = logging.Logger("locus_home_mqtt_transport")
_TRANSPORT_LOGGER.disabled = True

type TaskFactory = Callable[[Coroutine[Any, Any, None]], asyncio.Task[None]]

# Infrequent reconciliation bounds stale state/access and exercises token renewal.
_RECONCILE_INTERVAL = 15 * 60
_STABLE_SESSION_SECONDS = 60
_KEEPALIVE = 15
_MQTT_TIMEOUT = 10
_REPORT_TIMEOUT = 8
_MIN_REFRESH_INTERVAL = 30


class MqttConnectionError(ClientFailure):
    """The broker connection could not be established."""


class MqttConnection:
    """One connection per account, with bounded reconnect backoff."""

    def __init__(
        self,
        api: LocusHomeApi,
        credentials: tuple[MqttCredentials, ...],
        tls_context: ssl.SSLContext,
        *,
        on_auth_failed: Callable[[], None] | None = None,
        devices: DeviceStore | None = None,
    ) -> None:
        self._api = api
        self._initial_credentials = credentials
        self._profile = api.profile
        self._tls_context = tls_context
        self._on_auth_failed = on_auth_failed
        self._identifier = f"lhha-{uuid4().hex[:16]}"
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._ready: asyncio.Future[bool] | None = None
        self._startup_auth_failed = False
        self._connected = False
        self._devices = devices
        self._active_client: aiomqtt.Client | None = None
        self._active_username: str | None = None
        self._publish_lock = asyncio.Lock()
        self._reconnect_requested = asyncio.Event()
        self._refresh_requested = asyncio.Event()
        self._pending_reports: dict[tuple[int, str], asyncio.Event] = {}

        if (
            tls_context.verify_mode != ssl.CERT_REQUIRED or not tls_context.check_hostname
        ):
            raise MqttConnectionError("MQTT requires certificate and hostname verification")
        port = self._profile.mqtt_port
        if (
            type(port) is not int or not 1 <= port <= 65535
            or self._profile.mqtt_transport not in ("tcp", "websockets")
            or (
                self._profile.mqtt_transport == "websockets"
                and (
                    not self._profile.mqtt_websocket_path
                    or not self._profile.mqtt_websocket_path.startswith("/")
                )
            )
        ):
            raise MqttConnectionError("MQTT environment configuration incomplete")

    @property
    def connected(self) -> bool:
        """Whether the broker session is currently established."""
        return self._connected

    def _client(self, credentials: tuple[MqttCredentials, ...]) -> aiomqtt.Client:
        # The account API is expected to return one credential pair.
        if len(credentials) != 1:
            raise InvalidResponse("Unexpected number of MQTT credentials")
        credential = credentials[0]
        return aiomqtt.Client(
            hostname=self._profile.mqtt_hostname,
            port=self._profile.mqtt_port,
            username=credential.username,
            password=credential.password,
            identifier=self._identifier,
            protocol=aiomqtt.ProtocolVersion.V311,
            clean_session=True,
            transport=self._profile.mqtt_transport,
            websocket_path=self._profile.mqtt_websocket_path,
            tls_context=self._tls_context,
            tls_insecure=False,
            keepalive=_KEEPALIVE,
            timeout=_MQTT_TIMEOUT,
            max_queued_incoming_messages=1000,
            logger=_TRANSPORT_LOGGER,
        )

    async def async_start(self, create_task: TaskFactory) -> None:
        """Return only after the broker accepts the first connection."""
        if self._task is not None or self._stop.is_set():
            raise MqttConnectionError("MQTT connection already started or stopped")
        self._ready = asyncio.get_running_loop().create_future()
        self._task = create_task(self._run())
        try:
            if not await asyncio.shield(self._ready):
                await self.async_stop()
                if self._startup_auth_failed:
                    raise InvalidAuth("Account access rejected")
                raise MqttConnectionError("MQTT connection unavailable")
        except asyncio.CancelledError:
            await self.async_stop()
            raise

    async def async_stop(self) -> None:
        """Stop reconnecting and wait for the connection to close."""
        self._stop.set()
        self._clear_session()
        if self._task is not None:
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    def _clear_session(self) -> None:
        self._connected = False
        self._active_client = None
        self._active_username = None
        if self._devices is not None:
            self._devices.set_connected(False)

    def _invalidate_session(self, client: aiomqtt.Client) -> None:
        """A failed publish can reveal a broken connection before the reader does."""
        if client is self._active_client:
            self._reconnect_requested.set()
            self._clear_session()

    async def async_set_attribute(
        self, node_id: int, field: str, value: object, *, nodetype: int | None = None
    ) -> None:
        """Publish once, then observe reported state without assuming actuation."""
        # A queued action must not survive a reconnect or be applied to a new session.
        requested_client = self._active_client
        if type(node_id) is not int or not isinstance(field, str):
            raise MqttConnectionError("Device command unavailable or invalid")
        key = (node_id, field)
        pending: asyncio.Event | None = None
        try:
            async with self._publish_lock:
                client = self._active_client
                username = self._active_username
                root = self._profile.mqtt_root_topic
                if (
                    self._stop.is_set() or not self._connected or client is None
                    or client is not requested_client or username is None or root is None
                    or self._devices is None
                ):
                    raise MqttConnectionError("Device unavailable")
                try:
                    encoded = self._devices.encode_command(node_id, field, value, nodetype=nodetype)
                    topic, payload = node_command(root, username, node_id, field, encoded)
                except ValueError:
                    raise MqttConnectionError("Device command unavailable or invalid") from None
                node = self._devices.node(node_id)
                assert node is not None and node.profile is not None
                expected = node.profile.attributes[field](encoded)
                # A newer explicit command to the same control supersedes a pending
                # observation. Independent relay/dimmer controls do not interfere.
                previous = self._pending_reports.get(key)
                pending = asyncio.Event()
                self._pending_reports[key] = pending
                if previous is not None:
                    previous.set()
                try:
                    await client.publish(topic, payload, qos=1, retain=False)
                except (aiomqtt.MqttError, OSError, TimeoutError):
                    self._invalidate_session(client)
                    _LOGGER.warning("Locus-Home MQTT command acknowledgment unavailable")
                    raise MqttConnectionError("Device command could not be confirmed by broker") from None
                except ValueError:
                    raise MqttConnectionError("Device command could not be sent") from None

            # Do not keep the publish lock while waiting for device reports. An
            # acknowledgement from the broker is not a device acknowledgement.
            await self._wait_for_report(client, key, node.nodetype, expected, pending)
        finally:
            if pending is not None and self._pending_reports.get(key) is pending:
                del self._pending_reports[key]

    async def _wait_for_report(
        self, client: aiomqtt.Client, key: tuple[int, str], nodetype: int,
        expected: Value, pending: asyncio.Event,
    ) -> None:
        """Wait briefly for matching service-reported state, not a causal ACK."""
        assert self._devices is not None
        node_id, field = key

        def current_value() -> Value:
            node = self._devices.node(node_id)
            if (
                not self._connected or client is not self._active_client
                or not self._devices.available(node_id) or node is None
                or node.nodetype != nodetype or node.profile is None
                or field not in node.profile.commands
            ):
                return None
            return node.value(field)

        def changed() -> None:
            current = current_value()
            if current is None or current == expected:
                pending.set()

        unsubscribe = self._devices.listen(node_id, changed)
        try:
            deadline = asyncio.get_running_loop().time() + _REPORT_TIMEOUT
            while True:
                pending.clear()
                current = current_value()
                if current is None:
                    raise MqttConnectionError("Device became unavailable; command outcome unknown")
                if self._pending_reports.get(key) is not pending or current == expected:
                    return
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                try:
                    await asyncio.wait_for(pending.wait(), timeout=remaining)
                except TimeoutError:
                    # Re-evaluate the reported value and session at the deadline.
                    continue
            # The broker may still be healthy. Reconcile state, not reconnect or
            # resend the command. No report is not proof of a failed actuation.
            self._refresh_requested.set()
            _LOGGER.warning("Locus-Home requested device state not reported; refreshing state")
            raise MqttConnectionError("Requested device state was not reported; check device state")
        finally:
            unsubscribe()

    async def _prepare_subscription(
        self, client: aiomqtt.Client, username: str
    ) -> str | None:
        if self._devices is None:
            return None
        root = self._profile.mqtt_root_topic
        if root is None:
            raise MqttConnectionError("MQTT environment configuration incomplete")
        try:
            topic = update_topic(root, username)
        except ValueError:
            raise MqttConnectionError("MQTT topic configuration invalid") from None
        result = await client.subscribe(topic, qos=1)
        if tuple(result) not in ((0,), (1,)):
            raise MqttConnectionError("MQTT subscription rejected")
        # Subscribe before refreshing so changes during the REST request are queued.
        self._devices.set_snapshot(await self._api.get_nodes())
        # Process already queued updates before exposing the session as usable.
        messages = client.messages
        for _ in range(len(messages)):
            self._receive_message(await anext(messages), topic)
        return topic

    def _receive_message(self, message: aiomqtt.Message, topic: str | None) -> None:
        if (
            self._devices is not None and str(message.topic) == topic
            and not message.retain
        ):
            self._devices.receive(message.payload)

    async def _wait_for_disconnect(
        self, client: aiomqtt.Client, topic: str | None = None
    ) -> None:
        """Consume only the subscribed account topic until disconnect or unload."""
        async def watch() -> None:
            async for message in client.messages:
                self._receive_message(message, topic)

        tasks = [
            asyncio.create_task(watch()),
            asyncio.create_task(self._stop.wait()),
            asyncio.create_task(self._reconnect_requested.wait()),
        ]
        if self._devices is not None:
            tasks.append(asyncio.create_task(self._reconcile()))
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            # Surface authentication/transport failures to the session owner.
            for task in tasks:
                if task in done:
                    await task
        finally:
            # Disable controls before closing the session or cancelling children.
            self._clear_session()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _reconcile(self) -> None:
        """Verify account access; coalesce and rate-limit expedited refreshes."""
        assert self._devices is not None
        last_refresh: float | None = None
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._refresh_requested.wait(), timeout=_RECONCILE_INTERVAL)
                if last_refresh is not None:
                    remaining = _MIN_REFRESH_INTERVAL - (time.monotonic() - last_refresh)
                    if remaining > 0:
                        await asyncio.sleep(min(remaining, _RECONCILE_INTERVAL))
            except TimeoutError:
                pass
            if self._stop.is_set():
                return
            self._refresh_requested.clear()
            last_refresh = time.monotonic()
            self._devices.begin_refresh()
            try:
                self._devices.set_snapshot(await self._api.get_nodes())
                _LOGGER.debug("Locus-Home account and device state reconciled")
            except BaseException:
                # Any failed refresh invalidates the usable session; reconnect or reauth.
                self._clear_session()
                raise
            finally:
                self._devices.cancel_refresh()

    async def _run(self) -> None:
        """Maintain connectivity; fail initial setup rather than hide an error."""
        ready = self._ready
        assert ready is not None
        delay = 1
        credentials = self._initial_credentials
        self._initial_credentials = ()  # Do not keep a second copy for the entry's lifetime.
        try:
            while not self._stop.is_set():
                try:
                    if ready.done():
                        credentials = await self._api.get_mqtt_credentials()
                    if self._stop.is_set():
                        return
                    async with self._client(credentials) as client:
                        if self._stop.is_set():
                            return
                        try:
                            username = credentials[0].username
                            topic = await self._prepare_subscription(client, username)
                            if self._stop.is_set():
                                return
                            self._reconnect_requested = asyncio.Event()
                            self._refresh_requested = asyncio.Event()
                            self._connected = True
                            self._active_client = client
                            self._active_username = username
                            if self._devices is not None:
                                self._devices.set_connected(True)
                            if not ready.done():
                                ready.set_result(True)
                            _LOGGER.info("Locus-Home MQTT connection established")
                            if topic is not None:
                                _LOGGER.info("Locus-Home device subscription and discovery ready")
                            session_started = time.monotonic()
                            try:
                                await self._wait_for_disconnect(client, topic)
                            finally:
                                if time.monotonic() - session_started >= _STABLE_SESSION_SECONDS:
                                    delay = 1
                        finally:
                            self._clear_session()
                except (InvalidAuth, AccessDenied):
                    if not ready.done():
                        self._startup_auth_failed = True
                    elif not self._stop.is_set():
                        _LOGGER.warning("Locus-Home account requires reauthentication")
                        if self._on_auth_failed is not None:
                            self._on_auth_failed()
                    return
                except (aiomqtt.MqttError, ClientFailure, OSError, TimeoutError):
                    if not ready.done():
                        return
                    if not self._stop.is_set():
                        _LOGGER.warning("Locus-Home MQTT connection unavailable; retrying")
                except Exception:
                    # Third-party errors may include sensitive connection details.
                    _LOGGER.error("Locus-Home MQTT session failed unexpectedly")
                    if not ready.done():
                        return
                finally:
                    self._clear_session()
                    credentials = ()

                if self._stop.is_set():
                    return
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                except TimeoutError:
                    delay = min(delay * 2, 60)
        finally:
            self._clear_session()
            if not ready.done():
                ready.set_result(False)
