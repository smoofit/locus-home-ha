"""Production client connection settings; no selectable service endpoints."""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

PRODUCTION = "production"


@dataclass(frozen=True)
class EnvironmentProfile:
    """One environment's client connection settings."""

    key: str
    label: str
    hostname: str
    firebase_api_key: str = field(repr=False)
    mqtt_port: int | None = None
    mqtt_transport: Literal["tcp", "websockets"] | None = None
    mqtt_websocket_path: str | None = None
    api_path: str = "/api/locushome"
    mqtt_root_topic: str | None = None

    @property
    def api_base_url(self) -> str:
        return f"https://{self.hostname}{self.api_path}"

    @property
    def mqtt_hostname(self) -> str:
        return self.hostname

    def account_id(self, uid: str) -> str:
        """Namespace account identity by environment."""
        return f"{self.key}:{uid}"

    @property
    def entry_title(self) -> str:
        return f"Locus-Home ({self.label})"


PROFILES = MappingProxyType({
    PRODUCTION: EnvironmentProfile(
        key=PRODUCTION,
        label="Production",
        hostname="server-m1.smoofit.com",
        mqtt_port=9883,
        mqtt_transport="websockets",
        mqtt_websocket_path="/",
        mqtt_root_topic="smoofit",
        api_path="/api/locushome",
        firebase_api_key="AIzaSyBRzWNMTFOWJ8_Yl2BHrBVYxI5xLJ0aeko",
    ),
})


def get_profile(key: object) -> EnvironmentProfile:
    """Reject unknown/unconfigured environments rather than falling back."""
    if not isinstance(key, str) or key not in PROFILES:
        raise ValueError("Environment is unavailable")
    return PROFILES[key]
