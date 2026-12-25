"""Supported products and the small, explicit client-facing attribute contract."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

type Value = bool | int | float | str | None
type Decoder = Callable[[object], Value]
type Encoder = Callable[[object], Value]


def switch_state(value: object) -> bool | None:
    """Never interpret unexpected or missing values as off."""
    return bool(value) if type(value) is int and value in (0, 1) else None


def encode_switch(value: object) -> int:
    if type(value) is not bool:
        raise ValueError("Invalid switch command")
    return int(value)


def dimmer_level(value: object) -> int | None:
    """Percent output, including zero for off."""
    return value if type(value) is int and 0 <= value <= 100 else None


def encode_level(value: object) -> int:
    level = dimmer_level(value)
    if level is None:
        raise ValueError("Invalid dimmer level")
    return level


def load_type(config: object) -> int | None:
    """Extract only the client-facing load selector, not other settings."""
    return config & 0x0F if type(config) is int and config >= 0 else None


def level_to_brightness(level: int) -> int:
    return round(encode_level(level) * 255 / 100)


def brightness_to_level(brightness: object) -> int:
    if type(brightness) is not int or not 0 <= brightness <= 255:
        raise ValueError("Invalid brightness")
    return max(1, round(brightness * 100 / 255)) if brightness else 0


def online_status(value: object) -> bool:
    return type(value) is int and value == 1


@dataclass(frozen=True)
class ProductProfile:
    """One product family: HA platforms, reported fields and writable fields.

    Attribute keys are the existing external protocol field names.
    Commands are explicitly allowlisted; reported fields are read-only by default.
    """
    platforms: frozenset[str]
    attributes: Mapping[str, Decoder]
    commands: Mapping[str, Encoder]

    def snapshot(self, data: Mapping[str, object]) -> dict[str, Value]:
        return {key: decode(data.get(key)) for key, decode in self.attributes.items()}

    def changes(self, data: Mapping[str, object]) -> dict[str, Value]:
        return {key: decode(data[key]) for key, decode in self.attributes.items() if key in data}


SWITCH = ProductProfile(
    frozenset({"switch"}),
    MappingProxyType({"state": switch_state}),
    MappingProxyType({"state": encode_switch}),
)
DIMMER = ProductProfile(
    frozenset({"light"}),
    MappingProxyType({"level": dimmer_level}),
    MappingProxyType({"level": encode_level}),
)
DIMMER_WITH_RELAY = ProductProfile(
    SWITCH.platforms | DIMMER.platforms,
    MappingProxyType({**SWITCH.attributes, **DIMMER.attributes}),
    MappingProxyType({**SWITCH.commands, **DIMMER.commands}),
)
NO_CONTROL = ProductProfile(frozenset(), MappingProxyType({}), MappingProxyType({}))

MPC = 13
MPC_PROFILES = MappingProxyType({2: DIMMER, 3: DIMMER_WITH_RELAY, 4: SWITCH, 9: NO_CONTROL})
PRODUCTS: Mapping[int, ProductProfile] = MappingProxyType({1: SWITCH})


def profile_for(nodetype: int, mode: int | None = None) -> ProductProfile | None:
    if nodetype == MPC:
        # Missing or unrecognized config must never enable a relay or dimmer.
        return MPC_PROFILES.get(mode, NO_CONTROL)
    return PRODUCTS.get(nodetype)


def supported_platforms() -> frozenset[str]:
    return frozenset(
        platform for product in (*PRODUCTS.values(), *MPC_PROFILES.values())
        for platform in product.platforms
    )


@dataclass(frozen=True, repr=False)
class Node:
    """Account-authorized node and only its mapped, validated attributes."""
    id: int
    name: str
    nodetype: int
    attributes: Mapping[str, Value]
    online: bool = False
    mode: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", MappingProxyType(dict(self.attributes)))

    @property
    def profile(self) -> ProductProfile | None:
        return profile_for(self.nodetype, self.mode)

    def supports(self, platform: str) -> bool:
        profile = self.profile
        return profile is not None and platform in profile.platforms

    def value(self, key: str) -> Value:
        return self.attributes.get(key)
