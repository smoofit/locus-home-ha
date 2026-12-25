"""Minimal Locus-Home client API."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from aiohttp import ClientError, ClientSession, ClientTimeout

from .auth import CannotConnect, ClientFailure, InvalidAuth, InvalidResponse, TokenManager
from .environment import EnvironmentProfile
from .device_mapping import MPC, Node, load_type, online_status, profile_for


class AccessDenied(ClientFailure):
    """The account is not permitted to access a resource."""


class NoMqttCredentials(ClientFailure):
    """No MQTT credentials are available for this account."""


@dataclass(frozen=True)
class MqttCredentials:
    """Account credentials (memory only)."""

    username: str = field(repr=False)
    password: str = field(repr=False)


class LocusHomeApi:
    """Use only the external account API."""

    def __init__(self, session: ClientSession, tokens: TokenManager) -> None:
        self._session = session
        self._tokens = tokens

    @property
    def profile(self) -> EnvironmentProfile:
        return self._tokens.profile

    async def _get(self, path: str) -> list:
        token = await self._tokens.id_token()
        for attempt in range(2):
            try:
                async with self._session.get(
                    f"{self._tokens.profile.api_base_url}/{path}/",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=ClientTimeout(total=15),
                    allow_redirects=False,
                ) as response:
                    status = response.status
                    if status == 200:
                        try:
                            data = await response.json()
                        except (ClientError, ValueError, RecursionError):
                            raise InvalidResponse("Unexpected API response") from None
                        if not isinstance(data, list):
                            raise InvalidResponse("Unexpected API response")
                        return data
                    if status == 403:
                        raise AccessDenied("API access denied")
                    if status == 404 and path == "mqttuserclients":
                        raise NoMqttCredentials("MQTT credentials unavailable")
                    if status == 429 or status >= 500:
                        raise CannotConnect("API temporarily unavailable")
                    if status != 401:
                        raise InvalidResponse("Unexpected API status")
            except (ClientError, asyncio.TimeoutError):
                raise CannotConnect("API connection failed") from None
            if attempt == 0:
                token = await self._tokens.id_token(rejected_token=token)
        raise InvalidAuth("API authentication rejected")

    async def get_mqtt_credentials(self) -> tuple[MqttCredentials, ...]:
        """Retrieve and validate account-scoped credentials."""
        data = await self._get("mqttuserclients")
        if not data:
            raise NoMqttCredentials("MQTT credentials unavailable")
        if len(data) != 1:
            raise InvalidResponse("Unexpected credentials response")
        result = []
        for item in data:
            if not isinstance(item, dict):
                raise InvalidResponse("Unexpected credentials response")
            username, password = item.get("username"), item.get("pw_text")
            if not all(isinstance(v, str) and v.strip() for v in (username, password)):
                raise InvalidResponse("Unexpected credentials response")
            result.append(MqttCredentials(username, password))
        return tuple(result)

    async def get_nodes(self) -> tuple[Node, ...]:
        """Retrieve only the device discovery fields needed by the client."""
        data = await self._get("nodes")
        result = []
        seen: set[int] = set()
        for item in data:
            if not isinstance(item, dict):
                raise InvalidResponse("Unexpected device response")
            node_id, name, node_type = (
                item.get("id"), item.get("name"), item.get("nodetype")
            )
            if (
                type(node_id) is not int
                or node_id <= 0
                or type(node_type) is not int
                or node_id in seen
            ):
                raise InvalidResponse("Unexpected device response")
            seen.add(node_id)
            details = item.get("data")
            details = details if isinstance(details, dict) else {}
            mode = load_type(details.get("config")) if node_type == MPC else None
            profile = profile_for(node_type, mode)
            if profile is None:
                continue
            if not isinstance(name, str):
                raise InvalidResponse("Unexpected device response")
            result.append(Node(
                node_id, name, node_type, profile.snapshot(details),
                online_status(details.get("status")), mode,
            ))
        return tuple(result)


@dataclass(repr=False)
class RuntimeData:
    """Short-lived result of setup access validation."""

    api: LocusHomeApi
    mqtt_credentials: tuple[MqttCredentials, ...]
    nodes: tuple[Node, ...]


async def validate_access(api: LocusHomeApi) -> RuntimeData:
    """Confirm access to both endpoints before completing setup."""
    credentials = await api.get_mqtt_credentials()
    nodes = await api.get_nodes()
    return RuntimeData(api, credentials, nodes)
