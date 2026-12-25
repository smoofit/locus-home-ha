"""Firebase client authentication."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import logging
import time

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import CONF_ENVIRONMENT
from .environment import EnvironmentProfile

_LOGGER = logging.getLogger(__name__)


class ClientFailure(Exception):
    """Client error with a safe, fixed error message."""


class InvalidAuth(ClientFailure):
    """Credentials were rejected."""


class CannotConnect(ClientFailure):
    """Temporary connection or service failure."""


class InvalidResponse(ClientFailure):
    """The service returned an unexpected response."""


@dataclass(frozen=True)
class Tokens:
    """Short-lived session data, never included in a repr."""

    uid: str = field(repr=False)
    email: str = field(repr=False)
    id_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    expires_at: float = field(repr=False)
    environment: str = field(repr=False)


def _parse_tokens(
    payload: object, *, refresh: bool, environment: str, email: str = ""
) -> Tokens:
    """Validate the minimum response fields."""
    if not isinstance(payload, dict):
        raise InvalidResponse("Unexpected authentication response")
    keys = (
        ("user_id", "id_token", "refresh_token", "expires_in")
        if refresh
        else ("localId", "idToken", "refreshToken", "expiresIn")
    )
    try:
        uid, id_token, refresh_token, expiry = (payload[key] for key in keys)
        if not refresh:
            email = payload.get("email", email)
        if not all(
            isinstance(value, str) and value.strip()
            for value in (uid, email, id_token, refresh_token)
        ):
            raise ValueError
        expires_in = int(expiry)
        if isinstance(expiry, bool) or expires_in <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError):
        raise InvalidResponse("Unexpected authentication response") from None
    return Tokens(uid, email, id_token, refresh_token, time.time() + expires_in, environment)


class FirebaseAuthClient:
    """Authenticate using the Firebase client REST API."""

    def __init__(self, session: ClientSession, profile: EnvironmentProfile) -> None:
        self._session = session
        self._profile = profile

    @property
    def profile(self) -> EnvironmentProfile:
        return self._profile

    async def _post(self, url: str, **kwargs) -> dict:
        try:
            async with self._session.post(
                url,
                params={"key": self._profile.firebase_api_key},
                timeout=ClientTimeout(total=15),
                allow_redirects=False,
                **kwargs,
            ) as response:
                if response.status == 429 or response.status >= 500:
                    raise CannotConnect("Authentication service unavailable")
                if response.status != 200:
                    # Only use known error codes; never propagate a response body.
                    if response.status in (400, 401, 403):
                        try:
                            body = await response.json()
                            code = body["error"]["message"]
                        except (ClientError, ValueError, KeyError, TypeError, RecursionError):
                            code = ""
                        rejected = {
                            "INVALID_ID_TOKEN", "INVALID_REFRESH_TOKEN",
                            "TOKEN_EXPIRED", "USER_DISABLED", "USER_NOT_FOUND",
                            "EMAIL_NOT_FOUND", "INVALID_PASSWORD",
                            "INVALID_LOGIN_CREDENTIALS", "INVALID_EMAIL",
                            "MISSING_PASSWORD", "MISSING_REFRESH_TOKEN",
                        }
                        if isinstance(code, str) and code in rejected:
                            raise InvalidAuth("Authentication rejected")
                        if isinstance(code, str) and code.startswith(
                            "TOO_MANY_ATTEMPTS_TRY_LATER"
                        ):
                            raise CannotConnect("Authentication temporarily unavailable")
                    raise InvalidResponse("Authentication request rejected")
                try:
                    data = await response.json()
                except (ClientError, ValueError, RecursionError):
                    raise InvalidResponse("Unexpected authentication response") from None
                if not isinstance(data, dict):
                    raise InvalidResponse("Unexpected authentication response")
                return data
        except (ClientError, asyncio.TimeoutError):
            raise CannotConnect("Authentication service unavailable") from None

    async def sign_in(self, email: str, password: str) -> Tokens:
        """Authenticate an existing account."""
        payload = await self._post(
            "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword",
            json={"email": email, "password": password, "returnSecureToken": True},
        )
        return _parse_tokens(payload, refresh=False, environment=self.profile.key, email=email)

    async def refresh(self, refresh_token: str, email: str) -> Tokens:
        """Exchange a refresh token for a new ID token."""
        payload = await self._post(
            "https://securetoken.googleapis.com/v1/token",
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        )
        return _parse_tokens(payload, refresh=True, environment=self.profile.key, email=email)


class TokenManager:
    """Refresh on demand, serialize refreshes, and persist rotated tokens."""

    def __init__(
        self,
        auth: FirebaseAuthClient,
        account: Mapping[str, str],
        *,
        tokens: Tokens | None = None,
        on_refresh: Callable[[str], None] | None = None,
    ) -> None:
        if account.get(CONF_ENVIRONMENT) != auth.profile.key:
            raise InvalidAuth("Account environment mismatch")
        if tokens is not None and (
            tokens.environment != auth.profile.key or tokens.uid != account["uid"]
            or tokens.refresh_token != account["refresh_token"]
        ):
            raise InvalidAuth("Account session mismatch")
        self._auth = auth
        self._uid = account["uid"]
        self._email = account["email"]
        self._refresh_token = account["refresh_token"]
        self._tokens = tokens
        self._on_refresh = on_refresh
        self._lock = asyncio.Lock()

    @property
    def profile(self) -> EnvironmentProfile:
        return self._auth.profile

    @property
    def refresh_token(self) -> str:
        return self._refresh_token

    async def id_token(self, *, rejected_token: str | None = None) -> str:
        """Return a valid token, refreshing early or after a rejected request."""
        async with self._lock:
            tokens = self._tokens
            if (
                tokens is not None
                and tokens.expires_at > time.time() + 60
                and tokens.id_token != rejected_token
            ):
                return tokens.id_token
            tokens = await self._auth.refresh(self._refresh_token, self._email)
            if tokens.uid != self._uid or tokens.environment != self.profile.key:
                raise InvalidAuth("Account mismatch")
            if self._on_refresh is not None and tokens.refresh_token != self._refresh_token:
                self._on_refresh(tokens.refresh_token)
            self._refresh_token = tokens.refresh_token
            self._tokens = tokens
            _LOGGER.debug("Locus-Home account token refreshed")
            return tokens.id_token
