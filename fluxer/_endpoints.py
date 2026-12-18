"""Instance discovery: the API, gateway, media and CDN URLs of a Fluxer instance.

The URLs come from the instance's unauthenticated ``/.well-known/fluxer``
document; other hosts are never guessed from the API URL. With an explicit
`api_url` and no `instance_url`, REST works without discovery, but the other
services (gateway, media, CDN) are unavailable.
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

import aiohttp

__all__: tuple[str, ...] = ()

# The official instance. Its API and Gateway URLs come from discovery, so they
# follow Fluxer's own moves (fluxer.app to fluxer.com in 2026) without a release.
DEFAULT_INSTANCE_URL = "https://fluxer.com"


class Endpoints:
    """The service base URLs of one Fluxer instance, filled in by discovery."""

    def __init__(self, instance_url: str | None, api_url: str | None) -> None:
        """Store the instance and REST settings; nothing is fetched yet.

        Args:
            instance_url: The instance's origin, such as ``https://fluxer.com``,
                whose discovery document is read. Defaults to the official
                instance when `api_url` is also `None`.
            api_url: A REST base URL to use instead of the discovered one, already
                including the API version and any path prefix.

        Raises:
            ValueError: `api_url` isn't an absolute HTTP(S) URL, or has
                credentials, a query or a fragment.
        """
        self._origin = instance_url or (
            DEFAULT_INSTANCE_URL if api_url is None else None
        )
        self._override = api_url.rstrip("/") if api_url else None
        if self._override is not None:
            parts = urlsplit(self._override)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.netloc
                or parts.username
                or parts.password
                or parts.query
                or parts.fragment
            ):
                raise ValueError(
                    "api_url must be an absolute HTTP base without credentials, query, or fragment"
                )
        self._values: dict[str, str] = {}
        self._ready = False
        self._lock = asyncio.Lock()

    async def initialize(self, session: aiohttp.ClientSession) -> None:
        """Fetch the discovery document, once.

        Later calls return immediately. If the fetch fails, the next call tries
        again. Does nothing when no instance URL is configured.

        Args:
            session: The HTTP session to fetch the document with.

        Raises:
            ValueError: The instance URL is invalid, or the document lacks a valid
                URL for one of the required services.
            aiohttp.ClientError: The request failed.
        """
        async with self._lock:
            if self._ready:
                return
            if self._origin is not None:
                parsed = urlsplit(self._origin)
                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.netloc
                    or parsed.username
                    or parsed.password
                ):
                    raise ValueError("instance_url must be an absolute HTTP origin")
                url = f"{parsed.scheme}://{parsed.netloc}/.well-known/fluxer"
                async with session.get(url) as response:
                    response.raise_for_status()
                    document = await response.json()
                values = (
                    document.get("endpoints") if isinstance(document, dict) else None
                )
                if not isinstance(values, dict):
                    raise ValueError("Instance discovery has no endpoints object")
                for name in (
                    "api_public",
                    "gateway",
                    "media",
                    "static_cdn",
                    "invite",
                    "webapp",
                ):
                    value = values.get(name)
                    if not isinstance(value, str):
                        raise ValueError(f"Instance discovery has no {name} URL")
                    parts = urlsplit(value)
                    schemes = {"ws", "wss"} if name == "gateway" else {"http", "https"}
                    if (
                        parts.scheme not in schemes
                        or not parts.netloc
                        or parts.username
                        or parts.password
                    ):
                        raise ValueError(
                            f"Instance discovery has an invalid {name} URL"
                        )
                self._values = dict(values)
            self._ready = True

    @property
    def api(self) -> str:
        """The versioned REST base URL.

        This is the `api_url` override when one was given, otherwise the
        discovered API URL plus ``/v1``.
        """
        if self._override is not None:
            return self._override
        return self.base("api_public").rstrip("/") + "/v1"

    def base(self, name: str) -> str:
        """Return the discovered base URL of a service.

        Args:
            name: The service name from the discovery document, such as
                ``"gateway"``, ``"media"`` or ``"static_cdn"``.

        Returns:
            The service's base URL.

        Raises:
            RuntimeError: Discovery hasn't run, or no instance URL was configured.
        """
        try:
            return self._values[name]
        except KeyError:
            raise RuntimeError(
                f"The {name} endpoint is unavailable; configure instance_url and initialize the client"
            ) from None


def asset_url(http: object | None, service: str, path: str) -> str:
    """Build an absolute URL on one of the client's discovered services.

    Args:
        http: The model's HTTP client, or `None` for an unbound model.
        service: The service name, such as ``"media"`` or ``"static_cdn"``.
        path: The path under that service's base URL.

    Returns:
        The absolute URL.

    Raises:
        RuntimeError: There's no initialised client with an instance URL.
    """
    endpoints = getattr(http, "_endpoints", None)
    if endpoints is None:
        raise RuntimeError("This URL requires an initialized client with instance_url")
    return endpoints.base(service).rstrip("/") + "/" + path.lstrip("/")
