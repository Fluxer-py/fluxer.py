"""The low-level HTTP client for the Fluxer REST API.

Holds `HTTPClient`, which sends one request per method and returns the decoded
JSON, plus the `Route` and `RateLimiter` helpers it uses. Most code should use
the model methods instead.
"""

from __future__ import annotations
import asyncio
import base64
import json as json_mod
import logging
import math
import re
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import quote
import aiohttp
import emoji as emoji_lib
from ._endpoints import Endpoints
from ._types import UNSET, UnsetType, PinPage
from .mentions import AllowedMentions, _resolve_allowed_mentions
from .models.embed import Embed
from .errors import (
    HTTPException,
    RateLimited,
    Unauthorized,
    NotFound,
    http_exception_from_status,
)
from .fluxer_models import (
    SearchAuthorType,
    SearchContentType,
    SearchEmbedType,
    SearchScope,
    SearchSortBy,
    SearchSortOrder,
)

__all__ = ("HTTPClient", "Route", "RateLimiter", "DEFAULT_API_URL")
log = logging.getLogger(__name__)
# The official instance's REST base. Clients discover it from
# https://fluxer.com/.well-known/fluxer instead of using this constant.
DEFAULT_API_URL = "https://fluxer.com/api/v1"

if TYPE_CHECKING:
    from .state import ConnectionState

# User sessions must declare this capability or thread routes return 404; bots
# ignore it (fluxer-docs/http-api/threads.mdx, "Route headers").
_THREADS_FEATURE = "channel_threads"
_THREADS_HEADERS = {"X-Fluxer-Features": _THREADS_FEATURE}
# Gated permission bits are only writable when declared: VIEW_CHANNEL_MEMBERS
# needs view_channel_members_permission and the thread bits need channel_threads.
_PERMISSION_FEATURE_HEADERS = {
    "X-Fluxer-Features": "view_channel_members_permission," + _THREADS_FEATURE
}
_ARCHIVE_DURATIONS = frozenset({60, 1440, 4320, 10080})


def _thread_fields(
    name: str | UnsetType,
    auto_archive_duration: int | UnsetType,
    rate_limit_per_user: int | None | UnsetType,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if not isinstance(name, UnsetType):
        if not 1 <= len(name) <= 100:
            raise ValueError("Thread names must be 1 to 100 characters")
        payload["name"] = name
    if not isinstance(auto_archive_duration, UnsetType):
        if auto_archive_duration not in _ARCHIVE_DURATIONS:
            raise ValueError("auto_archive_duration must be 60, 1440, 4320 or 10080")
        payload["auto_archive_duration"] = auto_archive_duration
    if not isinstance(rate_limit_per_user, UnsetType):
        if rate_limit_per_user is not None and not 0 <= rate_limit_per_user <= 21600:
            raise ValueError("rate_limit_per_user must be 0 to 21600 seconds")
        payload["rate_limit_per_user"] = rate_limit_per_user
    return payload


def _archived_page_params(before: str | None, limit: int) -> dict[str, Any]:
    if not 2 <= limit <= 100:
        raise ValueError("Archived thread lists accept a page of 2 to 100 threads")
    params: dict[str, Any] = {"limit": limit}
    if before is not None:
        params["before"] = before
    return params


def _thread_params(thread_id: int | str | None) -> dict[str, Any] | None:
    return {"thread_id": str(thread_id)} if thread_id is not None else None


def _payload_value(value: Any) -> Any:
    if isinstance(value, Embed):
        return value._to_request_dict()
    return value.to_dict() if hasattr(value, "to_dict") else value


def _get_user_agent() -> str:
    # Circular import: fluxer/__init__ imports this module, so read the version
    # at call time rather than while the package is still initializing.
    from . import __version__  # noqa: PLC0415

    return f"fluxer.py/{__version__} (https://github.com/akarealemil/fluxer.py)"


def _delay(value: Any, fallback: float = 1.0) -> float:
    try:
        result = float(value)
        return max(0.001, result) if math.isfinite(result) else fallback
    except (TypeError, ValueError):
        return fallback


def _multipart(
    payload: dict[str, Any], files: list[Any]
) -> Callable[[], aiohttp.FormData]:
    payload = dict(payload)
    payload["attachments"] = list(payload.get("attachments", [])) + [
        {
            "id": i,
            "filename": item["filename"],
            **(
                {"description": item["description"]}
                if item.get("description") is not None
                else {}
            ),
        }
        for i, item in enumerate(files)
    ]
    encoded = json_mod.dumps(payload)
    parts = [(item["filename"], bytes(item["data"])) for item in files]

    def build() -> aiohttp.FormData:
        form = aiohttp.FormData()
        form.add_field("payload_json", encoded, content_type="application/json")
        for i, (filename, content) in enumerate(parts):
            form.add_field(f"files[{i}]", content, filename=filename)
        return form

    return build


class Route:
    """One REST request target and its rate limit bucket.

    Attributes:
        method: The upper-case HTTP method, such as `GET`.
        path: The path template, such as `/channels/{channel_id}`. Safe to log.
        base_url: The API base to send to, or `None` to use the client's.
        params: The path parameter values, as strings.
        url: The full request URL. It can contain a webhook token, so don't log it.
        bucket: The rate limit key: the method, the path template and any
            `channel_id`, `guild_id` or `webhook_id` value.
    """

    def __init__(
        self, method: str, path: str, base_url: str | None = None, **params: Any
    ) -> None:
        """Build a route. This doesn't contact the API.

        Args:
            method: The HTTP method.
            path: The path template with `{name}` placeholders.
            base_url: An already-versioned API base that overrides the client's.
            **params: Values for the path placeholders. They are URL-encoded.
        """
        self.method: str = method.upper()
        self.path: str = path
        self.base_url: str | None = base_url.rstrip("/") if base_url else None
        self.params: dict[str, str] = {k: str(v) for k, v in params.items()}
        encoded = {k: quote(v, safe="@") for k, v in self.params.items()}
        self._suffix = path.format(**encoded)
        self.url: str = (self.base_url or "") + self._suffix
        self.bucket: str = f"{self.method} {path}"
        for key in ("channel_id", "guild_id", "webhook_id"):
            if key in self.params:
                self.bucket += f":{key}={self.params[key]}"


class RateLimiter:
    """Per-bucket request locking and rate limit waits for `HTTPClient`.

    Requests in the same bucket run one at a time. After a 429 the bucket (or every
    bucket, for a global limit) waits until the server's `retry_after` has passed.
    Buckets are merged once Fluxer reports the same `X-RateLimit-Bucket` for them.
    """

    def __init__(self) -> None:
        """Create a rate limiter with no buckets or waits."""
        self._locks: dict[str, asyncio.Lock] = {}
        self._reset_times: dict[str, float] = {}
        self._global_until = 0.0
        self._owners: dict[str, asyncio.Task[Any] | None] = {}
        self._bucket_hashes: dict[str, str] = {}
        self._held: dict[str, asyncio.Lock] = {}

    def _get_lock(self, bucket: str) -> asyncio.Lock:
        return self._locks.setdefault(
            self._bucket_hashes.get(bucket, bucket), asyncio.Lock()
        )

    async def acquire(self, bucket: str) -> None:
        """Wait for a bucket's lock and any rate limit wait on it.

        If the wait is cancelled, the lock is released again.

        Args:
            bucket: The `Route.bucket` of the request.
        """
        while True:
            lock = self._get_lock(bucket)
            await lock.acquire()
            if lock is self._get_lock(bucket):
                break
            lock.release()
        self._held[bucket] = lock
        self._owners[bucket] = asyncio.current_task()
        try:
            logged = False
            while True:
                until = max(
                    self._global_until,
                    self._reset_times.get(self._bucket_hashes.get(bucket, bucket), 0.0),
                )
                delay = until - asyncio.get_running_loop().time()
                if delay <= 0:
                    return
                if not logged:
                    log.debug(
                        "Bucket %s is rate limited, waiting %.2f seconds", bucket, delay
                    )
                    logged = True
                await asyncio.sleep(delay)
        except BaseException:
            self.release(bucket, {})
            raise

    def release(self, bucket: str, headers: Mapping[str, str]) -> None:
        """Record the response's bucket hash and release the bucket's lock.

        Does nothing unless the current task holds the lock.

        Args:
            bucket: The `Route.bucket` passed to `acquire()`.
            headers: The response headers, read for `X-RateLimit-Bucket`.
        """
        if (
            self._owners.get(bucket) is not asyncio.current_task()
            or bucket not in self._owners
        ):
            return
        try:
            values = {k.lower(): v for k, v in headers.items()}
            if "x-ratelimit-bucket" in values:
                previous = self._bucket_hashes.get(bucket, bucket)
                scope = bucket.partition(":")[2]
                identity = f"{values['x-ratelimit-bucket']}:{scope}"
                if previous == bucket:
                    log.debug(
                        "%s has found its initial rate limit bucket hash (%s)",
                        bucket,
                        identity,
                    )
                elif previous != identity:
                    log.debug(
                        "A route (%s) has changed hashes: %s -> %s",
                        bucket,
                        previous,
                        identity,
                    )
                self._bucket_hashes[bucket] = identity
                self._reset_times[identity] = max(
                    self._reset_times.get(previous, 0.0),
                    self._reset_times.get(identity, 0.0),
                )
        finally:
            self._owners.pop(bucket, None)
            self._held.pop(bucket).release()

    def set_global(self, retry_after: float) -> None:
        """Make every bucket wait, after a global rate limit.

        An existing longer wait is kept.

        Args:
            retry_after: Seconds to wait before the next request.
        """
        self._global_until = max(
            self._global_until, asyncio.get_running_loop().time() + retry_after
        )

    def _deny(self, bucket: str, retry_after: float) -> None:
        identity = self._bucket_hashes.get(bucket, bucket)
        self._reset_times[identity] = max(
            self._reset_times.get(identity, 0.0),
            asyncio.get_running_loop().time() + retry_after,
        )


class HTTPClient:
    """A low-level client for the Fluxer REST API.

    Most users should use the model methods (`Guild`, `Channel`, `Message` and so on)
    instead; they call this client for you. Use it directly only for a route those
    don't cover.

    Each method sends one request and returns the decoded JSON body as plain dicts
    and lists, or `None` for an empty response. No models are built. Requests wait
    out rate limits and retry 429 and 5xx responses up to `max_retries` times.

    Example:
        ```python
        async with HTTPClient(token) as http:
            user = await http.get_current_user()
            print(user["username"])
        ```

    Note:
        A retried request that changes something may run twice. A global rate limit
        on a user session revokes the token; it is not retried and every later
        request raises `Unauthorized`.

    Attributes:
        token: The bot or user token. Don't log it.
        is_bot: Whether to send the token as `Bot <token>`.
        api_url: The versioned API base URL. `None` until instance discovery runs,
            unless you passed `api_url`.
        max_retries: How many times to retry a failed request after the first try.
        retry_forever: Whether to retry 5xx, 429 and connection failures with no
            limit.
    """

    _state: ConnectionState | None = None

    def __init__(
        self,
        token: str,
        *,
        is_bot: bool = True,
        api_url: str | None = None,
        instance_url: str | None = None,
        max_retries: int = 4,
        retry_forever: bool = False,
    ) -> None:
        """Configure the client. No connection is opened until the first request.

        Args:
            token: The bot token, or a user session token.
            is_bot: Whether `token` is a bot token.
            api_url: An already-versioned API base URL to use instead of discovery.
            instance_url: The instance origin to run discovery against. Defaults to
                the official instance.
            max_retries: How many times to retry a failed request.
            retry_forever: Whether to retry failed requests with no limit.

        Raises:
            ValueError: `max_retries` is negative.
        """
        if max_retries < 0:
            raise ValueError("max_retries must be nonnegative")
        self.token: str = token
        self.is_bot: bool = is_bot
        self.api_url: str | None = api_url.rstrip("/") if api_url else None
        self.max_retries: int = max_retries
        self.retry_forever: bool = retry_forever
        self._endpoints = Endpoints(instance_url, api_url)
        self._session: aiohttp.ClientSession | None = None
        self._rate_limiter = RateLimiter()
        self._invalidated = False
        self._user_id: int | None = None

    def _default_allowed_mentions(self) -> AllowedMentions | None:
        """Return the owning client's mention policy, if any."""
        return getattr(self._state, "allowed_mentions", None)

    def _edit_allowed_mentions(
        self, value: Any, content: str | None | UnsetType
    ) -> Any:
        """Resolve an edit's mention policy.

        Like the equivalent, the client default only applies when the text changes.
        """
        previous = (
            None if isinstance(content, UnsetType) else self._default_allowed_mentions()
        )
        return _resolve_allowed_mentions(value, previous)

    def _route(self, method: str, path: str, **params: Any) -> Route:
        return Route(method, path, **params)

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={"User-Agent": _get_user_agent()}
            )
        await self._endpoints.initialize(self._session)
        self.api_url = self._endpoints.api
        return self._session

    async def close(self) -> None:
        """Close the underlying HTTP session.

        Safe to call more than once.
        """
        if self._session and (not self._session.closed):
            await self._session.close()

    async def __aenter__(self) -> HTTPClient:
        """Open the session, run instance discovery and return this client.

        Returns:
            This client.
        """
        try:
            await self._ensure_session()
        except BaseException:
            await self.close()
            raise
        return self

    async def __aexit__(self, *args: Any) -> None:
        """Close the session when leaving the `async with` block.

        Args:
            *args: The exception info passed by `async with`.
        """
        await self.close()

    async def request(
        self,
        route: Route,
        *,
        json: Any = None,
        data: aiohttp.FormData | Callable[[], aiohttp.FormData] | None = None,
        params: Mapping[str, Any] | list[tuple[str, Any]] | None = None,
        reason: str | None = None,
        headers: Mapping[str, str] | None = None,
        max_retries: int | None = None,
        retry_forever: bool | None = None,
    ) -> Any:
        """Send a request and return the decoded response.

        Adds the `Authorization` header (except for webhook token routes), waits out
        rate limits, and retries 429 and 5xx responses and connection failures. A
        multipart body passed as a `FormData` object can't be replayed, so it is never
        retried; pass a factory to allow retries.

        Args:
            route: The route to call.
            json: The JSON body. `None` values inside it are sent as `null`.
            data: A multipart body, or a function that builds a fresh one per attempt.
            params: Query string parameters.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.
            headers: Extra headers. Don't pass `Authorization`.
            max_retries: Overrides the client's `max_retries` for this request.
            retry_forever: Overrides the client's `retry_forever` for this request.

        Returns:
            The decoded JSON body, the text of a non-JSON body, or `None` for an empty
            response.

        Raises:
            Unauthorized: The token is invalid, or a global rate limit revoked this user
                session earlier.
            Forbidden: The token lacks permission for the route.
            NotFound: The route's resource doesn't exist.
            RateLimited: Still rate limited after all retries.
            HTTPException: Any other failed response or connection error.
            ValueError: `headers` contains `Authorization`, `max_retries` is negative,
                or a JSON response body is invalid.
        """
        capability = "token" in route.params
        if self._invalidated and (not capability):
            raise Unauthorized(
                401,
                "UNAUTHORIZED",
                "User session was revoked by a global rate limit; supply a new token",
            )
        session = await self._ensure_session()
        base = route.base_url or self.api_url
        assert base is not None
        route.url = base + route._suffix
        request_headers = dict(headers or {})
        if any((k.lower() == "authorization" for k in request_headers)):
            raise ValueError("Authorization is managed by HTTPClient")
        if not capability and base == self.api_url:
            request_headers["Authorization"] = (
                f"Bot {self.token}" if self.is_bot else self.token
            )
        if reason is not None:
            request_headers["X-Audit-Log-Reason"] = reason
        retries = self.max_retries if max_retries is None else max_retries
        if retries < 0:
            raise ValueError("max_retries must be nonnegative")
        forever = self.retry_forever if retry_forever is None else retry_forever
        replayable = data is None or callable(data)
        attempt = 0
        last_error: HTTPException | None = None
        while True:
            await self._rate_limiter.acquire(route.bucket)
            response_headers: Mapping[str, str] = {}
            retry_delay = 0.0
            error: HTTPException | None = None
            response_received = False
            try:
                async with session.request(
                    route.method,
                    route.url,
                    json=json,
                    data=data() if callable(data) else data,
                    params=params,
                    headers=request_headers,
                    allow_redirects=False,
                ) as response:
                    response_received = True
                    response_headers = response.headers
                    log.debug("%s has returned %d", route.bucket, response.status)
                    raw = await response.text()
                    is_json = "json" in response.headers.get("Content-Type", "").lower()
                    if 200 <= response.status < 300:
                        if not raw:
                            return None
                        if is_json:
                            return json_mod.loads(raw)
                        return raw
                    try:
                        body = json_mod.loads(raw)
                    except (ValueError, TypeError):
                        body = {}
                    if not isinstance(body, dict):
                        body = {}
                    retry_delay = _delay(
                        body.get("retry_after"),
                        _delay(response.headers.get("Retry-After")),
                    )
                    error = http_exception_from_status(
                        response.status,
                        str(body.get("code", "UNKNOWN")),
                        str(
                            body.get(
                                "message", response.reason or "HTTP request failed"
                            )
                        ),
                        errors=body.get("errors"),
                        retry_after=retry_delay,
                        global_limit=body.get("global", False),
                        raw_data=body,
                        request_id=response.headers.get("X-Request-ID"),
                    )
                    last_error = error
                    if response.status == 429:
                        if body.get("global"):
                            log.warning(
                                "Global rate limit has been hit. Retrying in %.2f seconds.",
                                retry_delay,
                            )
                            self._rate_limiter.set_global(retry_delay)
                            if (
                                not self.is_bot
                                and (not capability)
                                and base == self.api_url
                                and self.token.startswith("flx_")
                            ):
                                log.error(
                                    "A global rate limit revoked the user session; "
                                    "a new token is required"
                                )
                                self._invalidated = True
                                if isinstance(error, RateLimited):
                                    error.session_invalidated = True
                                raise error
                        else:
                            log.warning(
                                "We are being rate limited. %s responded with 429. "
                                "Retrying in %.2f seconds.",
                                route.bucket,
                                retry_delay,
                            )
                            self._rate_limiter._deny(route.bucket, retry_delay)
                    elif response.status >= 500:
                        retry_delay = 1.0 + attempt
                        log.warning(
                            "%s returned %d, retrying in %.2f seconds (attempt %d)",
                            route.bucket,
                            response.status,
                            retry_delay,
                            attempt + 1,
                        )
                    else:
                        raise error
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if (
                    response_received
                    or not replayable
                    or (not forever and attempt >= retries)
                ):
                    if last_error is not None:
                        raise last_error from None
                    raise HTTPException(
                        0,
                        "TRANSPORT_ERROR",
                        f"Transport failed for {route.method} {route.path}",
                    ) from None
                retry_delay = 1.0 + attempt
                log.warning(
                    "Request %s failed with %s, retrying in %.2f seconds",
                    route.bucket,
                    type(exc).__name__,
                    retry_delay,
                )
            finally:
                self._rate_limiter.release(route.bucket, response_headers)
            if not replayable or (not forever and attempt >= retries):
                assert error is not None
                if error.status in (429,) or error.status >= 500:
                    log.warning(
                        "%s gave up after %d retries with status %d",
                        route.bucket,
                        attempt,
                        error.status,
                    )
                raise error
            attempt += 1
            if retry_delay:
                await asyncio.sleep(retry_delay)
                log.debug("Done sleeping for the rate limit. Retrying %s", route.bucket)

    async def get_gateway(self) -> dict[str, Any]:
        """Get the gateway URL to connect to.

        Bots call `GET /gateway/bot`. User accounts use the gateway URL from instance
        discovery and make no extra request.

        Returns:
            A dict with `url`; for bots, also the session start limits from `GET
            /gateway/bot`.

        Raises:
            HTTPException: The request failed.
            RuntimeError: Instance discovery found no gateway for a user account.
        """
        if self.is_bot:
            return await self.get_gateway_bot()
        await self._ensure_session()
        return {"url": self._endpoints.base("gateway")}

    async def get_gateway_bot(self) -> dict[str, Any]:
        """Get the bot gateway URL and session start limits.

        Calls `GET /gateway/bot`.

        Returns:
            The raw gateway payload.

        Raises:
            HTTPException: The request failed.
        """
        return await self.request(self._route("GET", "/gateway/bot"))

    async def get_current_user(self) -> dict[str, Any]:
        """Get the account that owns the token.

        Calls `GET /users/@me`.

        Returns:
            The raw user payload.

        Raises:
            HTTPException: The request failed.
        """
        return await self.request(self._route("GET", "/users/@me"))

    async def get_user(self, user_id: int | str) -> dict[str, Any]:
        """Get a user.

        Calls `GET /users/{user_id}`.

        Args:
            user_id: The user ID.

        Returns:
            The raw user payload.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/users/{user_id}", user_id=user_id)
        )

    async def get_user_profile(
        self, user_id: int | str, *, guild_id: int | str | None = None
    ) -> dict[str, Any]:
        """Get a user's full profile, such as bio, pronouns and banner.

        Calls `GET /users/{user_id}/profile`.

        Args:
            user_id: The user ID.
            guild_id: A guild to include the user's guild profile from.

        Returns:
            The raw profile payload, with `user` and `user_profile`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route("GET", "/users/{user_id}/profile", user_id=user_id)
        params = {"guild_id": str(guild_id)} if guild_id else None
        return await self.request(route, params=params)

    async def create_dm(self, user_id: int | str) -> dict[str, Any]:
        """Open a DM channel with a user, or get the existing one.

        Calls `POST /users/@me/channels`.

        Args:
            user_id: The user to message.

        Returns:
            The raw DM channel payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/users/@me/channels"),
            json={"recipient_id": str(user_id)},
        )

    async def refresh_attachment_urls(
        self, attachment_urls: list[str]
    ) -> dict[str, Any]:
        """Get freshly signed copies of attachment URLs.

        Calls `POST /attachments/refresh-urls`.

        Args:
            attachment_urls: 1 to 50 attachment URLs.

        Returns:
            A raw payload whose `refreshed_urls` list holds one `original` and
            `refreshed` pair per URL, in request order.

        Raises:
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/attachments/refresh-urls"),
            json={"attachment_urls": list(attachment_urls)},
        )

    async def get_current_user_guilds(
        self,
        *,
        before: int | str | None = None,
        after: int | str | None = None,
        limit: int | None = None,
        with_counts: bool | None = None,
    ) -> list[dict[str, Any]]:
        """List the guilds the current account is in, in ascending ID order.

        Calls `GET /users/@me/guilds`.

        Args:
            before: Only return guilds with a lower ID.
            after: Only return guilds with a higher ID.
            limit: The maximum number of guilds, 1 to 200. Fluxer defaults to 200.
            with_counts: Whether to include approximate member and online counts.

        Returns:
            A list of raw guild payloads.

        Raises:
            HTTPException: The request failed.
        """
        params: dict[str, Any] = {}
        if before is not None:
            params["before"] = str(before)
        if after is not None:
            params["after"] = str(after)
        if limit is not None:
            params["limit"] = limit
        if with_counts is not None:
            params["with_counts"] = "true" if with_counts else "false"
        return await self.request(
            self._route("GET", "/users/@me/guilds"), params=params or None
        )

    async def get_channel(self, channel_id: int | str) -> dict[str, Any]:
        """Get a channel.

        Calls `GET /channels/{channel_id}`.

        Args:
            channel_id: The channel ID.

        Returns:
            The raw channel payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/channels/{channel_id}", channel_id=channel_id)
        )

    async def trigger_typing(self, channel_id: int | str) -> None:
        """Show the typing indicator in a channel.

        Calls `POST /channels/{channel_id}/typing`.

        Args:
            channel_id: The channel ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/channels/{channel_id}/typing", channel_id=channel_id)
        )

    async def get_channel_invites(self, channel_id: int | str) -> list[dict[str, Any]]:
        """List a channel's invites.

        Calls `GET /channels/{channel_id}/invites`.

        Args:
            channel_id: The channel ID.

        Returns:
            A list of raw invite payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/channels/{channel_id}/invites", channel_id=channel_id)
        )

    async def create_channel_invite(
        self, channel_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Create an invite to a channel.

        Calls `POST /channels/{channel_id}/invites`.

        Args:
            channel_id: The channel ID.
            **payload: Body fields: `max_age`, `max_uses`, `temporary` and `unique`.

        Returns:
            The raw invite payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "POST", "/channels/{channel_id}/invites", channel_id=channel_id
            ),
            json=payload,
        )

    async def send_message(
        self,
        channel_id: int | str,
        *,
        content: str | None = None,
        embed: Any | None = None,
        embeds: list[Any] | None = None,
        files: list[Any] | None = None,
        message_reference: dict[str, Any] | None = None,
        allowed_mentions: Any | None = None,
        flags: int | None = None,
        nonce: str | int | None = None,
        favorite_meme_id: int | str | None = None,
        sticker_ids: list[int | str] | None = None,
        tts: bool | None = None,
        mention_author: bool | None = None,
    ) -> dict[str, Any]:
        """Send a message to a channel.

        Calls `POST /channels/{channel_id}/messages`. With `files` the request is sent
        as multipart form data.

        Args:
            channel_id: The channel ID.
            content: The message text.
            embed: A single embed; replaces `embeds` when given.
            embeds: Embeds, as `Embed` objects or dicts.
            files: Files to upload, as `File.to_dict()` dicts.
            message_reference: The message to reply to or forward, as a dict or an
                object with `to_dict()`.
            allowed_mentions: The mention policy, merged over the client default.
            flags: The message flags bitfield.
            nonce: A client value Fluxer echoes back on the created message.
            favorite_meme_id: A saved meme of the current user to attach.
            sticker_ids: The IDs of stickers to send, at most 3.
            tts: Whether to send the message as text-to-speech.
            mention_author: Whether a reply pings its author; overrides `replied_user`.

        Returns:
            The raw message payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "POST", "/channels/{channel_id}/messages", channel_id=channel_id
        )
        payload: dict[str, Any] = {}
        if content is not None:
            payload["content"] = content
        if embed is not None:
            embeds = [embed]
        if embeds is not None:
            normalized = []
            for e in embeds:
                if isinstance(e, Embed):
                    normalized.append(e.to_dict())
                else:
                    normalized.append(e)
            payload["embeds"] = normalized
        if message_reference is not None:
            payload["message_reference"] = _payload_value(message_reference)
        mentions = _resolve_allowed_mentions(
            UNSET if allowed_mentions is None else allowed_mentions,
            self._default_allowed_mentions(),
            mention_author=mention_author,
        )
        if not isinstance(mentions, UnsetType):
            payload["allowed_mentions"] = mentions
        if flags is not None:
            payload["flags"] = flags
        if nonce is not None:
            payload["nonce"] = nonce
        if favorite_meme_id is not None:
            payload["favorite_meme_id"] = str(favorite_meme_id)
        if sticker_ids is not None:
            payload["sticker_ids"] = [str(sticker_id) for sticker_id in sticker_ids]
        if tts is not None:
            payload["tts"] = tts
        if files:
            return await self.request(route, data=_multipart(payload, files))
        return await self.request(route, json=payload)

    async def get_message(
        self, channel_id: int | str, message_id: int | str
    ) -> dict[str, Any]:
        """Get a message.

        Calls `GET /channels/{channel_id}/messages/{message_id}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Returns:
            The raw message payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "GET",
            "/channels/{channel_id}/messages/{message_id}",
            channel_id=channel_id,
            message_id=message_id,
        )
        return await self.request(route)

    async def get_messages(
        self,
        channel_id: int | str,
        *,
        limit: int = 50,
        before: int | str | None = None,
        after: int | str | None = None,
        around: int | str | None = None,
    ) -> list[dict[str, Any]]:
        """Get one page of a channel's message history.

        Calls `GET /channels/{channel_id}/messages`.

        Args:
            channel_id: The channel ID.
            limit: The number of messages, 1 to 100.
            before: Only return messages before this message ID.
            after: Only return messages after this message ID.
            around: Return messages around this message ID.

        Returns:
            A list of raw message payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `limit` is outside 1 to 100.
        """
        if not 1 <= limit <= 100:
            raise ValueError(
                "Message history accepts a single page of 1 to 100 messages"
            )
        params: dict[str, Any] = {"limit": limit}
        if before:
            params["before"] = before
        if after:
            params["after"] = after
        if around:
            params["around"] = around
        route = self._route(
            "GET", "/channels/{channel_id}/messages", channel_id=channel_id
        )
        return await self.request(route, params=params)

    async def edit_message(
        self,
        channel_id: int | str,
        message_id: int | str,
        *,
        content: str | None | UnsetType = UNSET,
        embeds: list[dict[str, Any]] | None = None,
        allowed_mentions: Any | None | UnsetType = UNSET,
        flags: int | None = None,
        attachments: list[dict[str, Any]] | None = None,
        message_snapshots: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Edit a message.

        Calls `PATCH /channels/{channel_id}/messages/{message_id}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.
            content: The new message text. Leave it out to keep the text, or pass `None`
                to clear it.
            embeds: The new embeds. An empty list removes all embeds.
            allowed_mentions: The mention policy. The client default only applies when
                `content` changes.
            flags: The message flags bitfield.
            attachments: The attachments to keep, as attachment dicts. Ones left out are
                removed.
            message_snapshots: Must be `None`; forwarded snapshots can't be edited.

        Returns:
            The raw updated message payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `message_snapshots` was given.
        """
        route = self._route(
            "PATCH",
            "/channels/{channel_id}/messages/{message_id}",
            channel_id=channel_id,
            message_id=message_id,
        )
        payload: dict[str, Any] = {}
        if not isinstance(content, UnsetType):
            payload["content"] = content
        if embeds is not None:
            payload["embeds"] = embeds
        mentions = self._edit_allowed_mentions(allowed_mentions, content)
        if not isinstance(mentions, UnsetType):
            payload["allowed_mentions"] = mentions
        if flags is not None:
            payload["flags"] = flags
        if attachments is not None:
            payload["attachments"] = attachments
        if message_snapshots is not None:
            raise ValueError("Message snapshots are immutable")
        return await self.request(route, json=payload)

    async def delete_message(
        self, channel_id: int | str, message_id: int | str
    ) -> None:
        """Delete a message.

        Calls `DELETE /channels/{channel_id}/messages/{message_id}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "DELETE",
            "/channels/{channel_id}/messages/{message_id}",
            channel_id=channel_id,
            message_id=message_id,
        )
        await self.request(route)

    async def delete_messages(
        self, channel_id: int | str, message_ids: list[int | str]
    ) -> None:
        """Delete several messages in one request.

        Calls `POST /channels/{channel_id}/messages/bulk-delete`.

        Args:
            channel_id: The channel ID.
            message_ids: 1 to 100 message IDs. Fluxer has no age limit on them.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `message_ids` doesn't hold 1 to 100 IDs.
        """
        if not 1 <= len(message_ids) <= 100:
            raise ValueError("Bulk deletion requires between 1 and 100 message IDs")
        route = self._route(
            "POST", "/channels/{channel_id}/messages/bulk-delete", channel_id=channel_id
        )
        payload = {"message_ids": [str(mid) for mid in message_ids]}
        await self.request(route, json=payload)

    async def search_messages(
        self,
        *,
        scope: SearchScope | None = None,
        context_channel_id: int | str | None = None,
        context_guild_id: int | str | None = None,
        channel_ids: list[int | str] | None = None,
        channel_id: list[int | str] | None = None,
        hits_per_page: int | None = None,
        page: int | None = None,
        cursor: list[str] | None = None,
        min_id: int | str | None = None,
        max_id: int | str | None = None,
        content: str | None = None,
        contents: list[str] | None = None,
        exact_phrases: list[str] | None = None,
        exclude_channel_id: list[int | str] | None = None,
        author_id: list[int | str] | None = None,
        exclude_author_id: list[int | str] | None = None,
        author_type: list[SearchAuthorType] | None = None,
        exclude_author_type: list[SearchAuthorType] | None = None,
        mentions: list[int | str] | None = None,
        exclude_mentions: list[int | str] | None = None,
        mention_everyone: bool | None = None,
        pinned: bool | None = None,
        has: list[SearchContentType] | None = None,
        exclude_has: list[SearchContentType] | None = None,
        embed_type: list[SearchEmbedType] | None = None,
        exclude_embed_type: list[SearchEmbedType] | None = None,
        embed_provider: list[str] | None = None,
        exclude_embed_provider: list[str] | None = None,
        link_hostname: list[str] | None = None,
        exclude_link_hostname: list[str] | None = None,
        attachment_filename: list[str] | None = None,
        exclude_attachment_filename: list[str] | None = None,
        attachment_extension: list[str] | None = None,
        exclude_attachment_extension: list[str] | None = None,
        sort_by: SearchSortBy | None = None,
        sort_order: SearchSortOrder | None = None,
        include_nsfw: bool | None = None,
    ) -> dict[str, Any]:
        """Search messages.

        Calls `POST /search/messages`. Bots can only use the `current` scope, which
        needs `context_channel_id` or `context_guild_id`. Paginate with `page`; Fluxer
        ignores `cursor`. The response is either a result page or an `indexing` body
        while the index is built; `parse_search_response()` handles both.

        Args:
            scope: Where to search. Defaults to `current`.
            context_channel_id: The channel the `current` scope refers to.
            context_guild_id: The guild the `current` scope refers to.
            channel_ids: Only search these channels.
            channel_id: Only search these channels (the `channel_id` filter).
            hits_per_page: The page size.
            page: The page number, starting at 1.
            cursor: Sent as is; Fluxer doesn't use it for pagination.
            min_id: Only match messages with a higher ID.
            max_id: Only match messages with a lower ID.
            content: Text to search for.
            contents: Several texts to search for.
            exact_phrases: Phrases that must appear exactly.
            exclude_channel_id: Channels to leave out.
            author_id: Only match messages from these users.
            exclude_author_id: Leave out messages from these users.
            author_type: Only match these author kinds: `user`, `bot` or `webhook`.
            exclude_author_type: Leave out these author kinds.
            mentions: Only match messages mentioning these users.
            exclude_mentions: Leave out messages mentioning these users.
            mention_everyone: Only match messages that do or don't mention everyone.
            pinned: Only match pinned or unpinned messages.
            has: Only match messages with this content, such as `image` or `link`.
            exclude_has: Leave out messages with this content.
            embed_type: Only match messages with these embed types.
            exclude_embed_type: Leave out messages with these embed types.
            embed_provider: Only match embeds from these providers.
            exclude_embed_provider: Leave out embeds from these providers.
            link_hostname: Only match links to these hostnames.
            exclude_link_hostname: Leave out links to these hostnames.
            attachment_filename: Only match attachments with these filenames.
            exclude_attachment_filename: Leave out attachments with these filenames.
            attachment_extension: Only match attachments with these extensions.
            exclude_attachment_extension: Leave out attachments with these extensions.
            sort_by: Sort by `timestamp` or `relevance`.
            sort_order: `asc` or `desc`.
            include_nsfw: Whether to include NSFW channels the caller can see.

        Returns:
            The raw search payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            HTTPException: The request failed.
            ValueError: A bot asked for a scope other than `current`, or a `current`
                search has no context channel or guild.
        """
        resolved_scope = scope or "current"
        if self.is_bot and resolved_scope != "current":
            raise ValueError("Bot message searches only support scope='current'")
        if (
            resolved_scope == "current"
            and context_channel_id is None
            and (context_guild_id is None)
        ):
            raise ValueError(
                "scope='current' requires context_channel_id or context_guild_id"
            )
        payload: dict[str, Any] = {}
        values = {
            "scope": scope,
            "hits_per_page": hits_per_page,
            "page": page,
            "cursor": cursor,
            "content": content,
            "contents": contents,
            "exact_phrases": exact_phrases,
            "author_type": author_type,
            "exclude_author_type": exclude_author_type,
            "mention_everyone": mention_everyone,
            "pinned": pinned,
            "has": has,
            "exclude_has": exclude_has,
            "embed_type": embed_type,
            "exclude_embed_type": exclude_embed_type,
            "embed_provider": embed_provider,
            "exclude_embed_provider": exclude_embed_provider,
            "link_hostname": link_hostname,
            "exclude_link_hostname": exclude_link_hostname,
            "attachment_filename": attachment_filename,
            "exclude_attachment_filename": exclude_attachment_filename,
            "attachment_extension": attachment_extension,
            "exclude_attachment_extension": exclude_attachment_extension,
            "sort_by": sort_by,
            "sort_order": sort_order,
            "include_nsfw": include_nsfw,
        }
        payload.update(
            {key: value for key, value in values.items() if value is not None}
        )
        scalar_ids = {
            "context_channel_id": context_channel_id,
            "context_guild_id": context_guild_id,
            "min_id": min_id,
            "max_id": max_id,
        }
        payload.update(
            {key: str(value) for key, value in scalar_ids.items() if value is not None}
        )
        list_ids = {
            "channel_ids": channel_ids,
            "channel_id": channel_id,
            "exclude_channel_id": exclude_channel_id,
            "author_id": author_id,
            "exclude_author_id": exclude_author_id,
            "mentions": mentions,
            "exclude_mentions": exclude_mentions,
        }
        payload.update(
            {
                key: [str(item) for item in value]
                for key, value in list_ids.items()
                if value is not None
            }
        )
        return await self.request(self._route("POST", "/search/messages"), json=payload)

    async def get_pinned_messages(
        self,
        channel_id: int | str,
        *,
        limit: int | None = None,
        before: str | None = None,
    ) -> PinPage:
        """Get one page of a channel's pinned messages.

        Calls `GET /channels/{channel_id}/messages/pins`.

        Args:
            channel_id: The channel ID.
            limit: The maximum number of pins to return.
            before: An ISO 8601 pin timestamp; only older pins are returned.

        Returns:
            A raw payload with `items` (each a message and its `pinned_at`) and
            `has_more`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "GET", "/channels/{channel_id}/messages/pins", channel_id=channel_id
        )
        params: dict[str, Any] = {}
        if limit is not None:
            params["limit"] = limit
        if before is not None:
            params["before"] = before
        return await self.request(route, params=params or None)

    async def pin_message(self, channel_id: int | str, message_id: int | str) -> None:
        """Pin a message.

        Calls `PUT /channels/{channel_id}/pins/{message_id}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "PUT",
            "/channels/{channel_id}/pins/{message_id}",
            channel_id=channel_id,
            message_id=message_id,
        )
        await self.request(route)

    async def unpin_message(self, channel_id: int | str, message_id: int | str) -> None:
        """Unpin a message.

        Calls `DELETE /channels/{channel_id}/pins/{message_id}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "DELETE",
            "/channels/{channel_id}/pins/{message_id}",
            channel_id=channel_id,
            message_id=message_id,
        )
        await self.request(route)

    async def ack_message(self, channel_id: int | str, message_id: int | str) -> None:
        """Mark a channel as read up to a message.

        Calls `POST /channels/{channel_id}/messages/{message_id}/ack`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "POST",
            "/channels/{channel_id}/messages/{message_id}/ack",
            channel_id=channel_id,
            message_id=message_id,
        )
        await self.request(route, json={})

    async def ack_pins(self, channel_id: int | str) -> None:
        """Mark a channel's new pins as seen.

        Calls `POST /channels/{channel_id}/pins/ack`.

        Args:
            channel_id: The channel ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "POST", "/channels/{channel_id}/pins/ack", channel_id=channel_id
        )
        await self.request(route, json={})

    async def acknowledge_message(
        self, channel_id: int | str, message_id: int | str
    ) -> None:
        """Mark a channel as read up to a message. Alias of `ack_message()`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.ack_message(channel_id, message_id)

    async def acknowledge_pins(self, channel_id: int | str) -> None:
        """Mark a channel's new pins as seen. Alias of `ack_pins()`.

        Args:
            channel_id: The channel ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.ack_pins(channel_id)

    async def get_guild(self, guild_id: int | str) -> dict[str, Any]:
        """Get a guild.

        Calls `GET /guilds/{guild_id}`.

        Args:
            guild_id: The guild ID.

        Returns:
            The raw guild payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}", guild_id=guild_id)
        )

    async def get_guild_channels(self, guild_id: int | str) -> list[dict[str, Any]]:
        """List a guild's channels.

        Calls `GET /guilds/{guild_id}/channels`.

        Args:
            guild_id: The guild ID.

        Returns:
            A list of raw channel payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/channels", guild_id=guild_id)
        )

    async def get_guild_invites(self, guild_id: int | str) -> list[dict[str, Any]]:
        """List a guild's invites.

        Calls `GET /guilds/{guild_id}/invites`.

        Args:
            guild_id: The guild ID.

        Returns:
            A list of raw invite payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/invites", guild_id=guild_id)
        )

    async def get_guild_audit_logs(
        self, guild_id: int | str, **params: Any
    ) -> dict[str, Any]:
        """Get a guild's audit log.

        Calls `GET /guilds/{guild_id}/audit-logs`.

        Args:
            guild_id: The guild ID.
            **params: Query filters: `limit`, `before`, `after`, `user_id` and
                `action_type`.

        Returns:
            The raw audit log payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/audit-logs", guild_id=guild_id),
            params=params or None,
        )

    async def get_guild_member(
        self, guild_id: int | str, user_id: int | str
    ) -> dict[str, Any]:
        """Get a guild member.

        Calls `GET /guilds/{guild_id}/members/{user_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.

        Returns:
            The raw member payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "GET",
                "/guilds/{guild_id}/members/{user_id}",
                guild_id=guild_id,
                user_id=user_id,
            )
        )

    async def get_guild_members(
        self, guild_id: int | str, *, limit: int = 100, after: int | str | None = None
    ) -> list[dict[str, Any]]:
        """Get one page of a guild's members, in ascending user ID order.

        Calls `GET /guilds/{guild_id}/members`.

        Args:
            guild_id: The guild ID.
            limit: The number of members, 1 to 1000.
            after: Only return members with a higher user ID.

        Returns:
            A list of raw member payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/members", guild_id=guild_id),
            params=params,
        )

    async def create_guild(
        self, *, name: str, icon: bytes | None = None
    ) -> dict[str, Any]:
        """Create a guild owned by the current account.

        Calls `POST /guilds`.

        Args:
            name: The guild name, 2 to 100 characters.
            icon: PNG, JPEG or GIF bytes for the icon.

        Returns:
            The raw guild payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {"name": name}
        if icon:
            image_data = base64.b64encode(icon).decode("ascii")
            if icon.startswith(b"\x89PNG"):
                mime_type = "image/png"
            elif icon.startswith(b"\xff\xd8\xff"):
                mime_type = "image/jpeg"
            elif icon.startswith(b"GIF89a") or icon.startswith(b"GIF87a"):
                mime_type = "image/gif"
            else:
                mime_type = "image/png"
            payload["icon"] = f"data:{mime_type};base64,{image_data}"
        return await self.request(self._route("POST", "/guilds"), json=payload)

    async def delete_guild(self, guild_id: int | str, **proof: Any) -> None:
        """Delete a guild the current account owns.

        Calls `POST /guilds/{guild_id}/delete`. Fluxer requires sudo verification for
        this.

        Args:
            guild_id: The guild ID.
            **proof: Verification fields: `password`, or `mfa_method` with `mfa_code`,
                or `webauthn_response` with `webauthn_challenge`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route("POST", "/guilds/{guild_id}/delete", guild_id=guild_id),
            json=proof,
        )

    async def modify_guild(
        self,
        guild_id: int | str,
        *,
        name: str | None = None,
        icon: bytes | None | UnsetType = UNSET,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Edit a guild's settings.

        Calls `PATCH /guilds/{guild_id}`.

        Args:
            guild_id: The guild ID.
            name: The new name.
            icon: PNG or JPEG bytes for a new icon, or `None` to remove it. Leave it out
                to keep the icon.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw updated guild payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {}
        if name is not None:
            payload["name"] = name
        if not isinstance(icon, UnsetType):
            if icon is None:
                payload["icon"] = None
            else:
                image_data = base64.b64encode(icon).decode("ascii")
                if icon.startswith(b"\x89PNG"):
                    mime_type = "image/png"
                elif icon.startswith(b"\xff\xd8\xff"):
                    mime_type = "image/jpeg"
                else:
                    mime_type = "image/png"
                payload["icon"] = f"data:{mime_type};base64,{image_data}"
        payload.update(kwargs)
        return await self.request(
            self._route("PATCH", "/guilds/{guild_id}", guild_id=guild_id), json=payload
        )

    async def get_guild_roles(self, guild_id: int | str) -> list[dict[str, Any]]:
        """List a guild's roles.

        Calls `GET /guilds/{guild_id}/roles`.

        Args:
            guild_id: The guild ID.

        Returns:
            A list of raw role payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/roles", guild_id=guild_id)
        )

    async def create_guild_role(
        self,
        guild_id: int | str,
        *,
        name: str | None = None,
        permissions: int | None = None,
        color: int = 0,
        hoist: bool = False,
        mentionable: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Create a role.

        Calls `POST /guilds/{guild_id}/roles`. When `hoist` or `mentionable` is true, a
        second request (`modify_guild_role()`) sets them.

        Args:
            guild_id: The guild ID.
            name: The role name. Defaults to `new role`.
            permissions: The role's permission bitfield.
            color: The role colour as an RGB integer. `0` means no colour.
            hoist: Whether members with the role are listed separately.
            mentionable: Whether anyone can mention the role.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw role payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {
            "color": color,
            "name": name if name is not None else "new role",
        }
        if name is not None:
            payload["name"] = name
        if permissions is not None:
            payload["permissions"] = str(permissions)
        payload.update(kwargs)
        result = await self.request(
            self._route("POST", "/guilds/{guild_id}/roles", guild_id=guild_id),
            json=payload,
            headers=_PERMISSION_FEATURE_HEADERS,
        )
        if hoist or mentionable:
            result = await self.modify_guild_role(
                guild_id, result["id"], hoist=hoist, mentionable=mentionable
            )
        return result

    async def modify_guild_role(
        self,
        guild_id: int | str,
        role_id: int | str,
        *,
        name: str | None = None,
        permissions: int | None = None,
        color: int | None = None,
        hoist: bool | None = None,
        mentionable: bool | None = None,
        reason: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Edit a role.

        Calls `PATCH /guilds/{guild_id}/roles/{role_id}`.

        Args:
            guild_id: The guild ID.
            role_id: The role ID.
            name: The new name.
            permissions: The new permission bitfield.
            color: The new colour as an RGB integer.
            hoist: Whether members with the role are listed separately.
            mentionable: Whether anyone can mention the role.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw updated role payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {}
        if name is not None:
            payload["name"] = name
        if permissions is not None:
            payload["permissions"] = str(permissions)
        if color is not None:
            payload["color"] = color
        if hoist is not None:
            payload["hoist"] = hoist
        if mentionable is not None:
            payload["mentionable"] = mentionable
        payload.update(kwargs)
        return await self.request(
            self._route(
                "PATCH",
                "/guilds/{guild_id}/roles/{role_id}",
                guild_id=guild_id,
                role_id=role_id,
            ),
            json=payload,
            reason=reason,
            headers=_PERMISSION_FEATURE_HEADERS,
        )

    async def delete_guild_role(
        self, guild_id: int | str, role_id: int | str, *, reason: str | None = None
    ) -> None:
        """Delete a role.

        Calls `DELETE /guilds/{guild_id}/roles/{role_id}`.

        Args:
            guild_id: The guild ID.
            role_id: The role ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/guilds/{guild_id}/roles/{role_id}",
                guild_id=guild_id,
                role_id=role_id,
            ),
            reason=reason,
        )

    async def add_guild_member_role(
        self,
        guild_id: int | str,
        user_id: int | str,
        role_id: int | str,
        *,
        reason: str | None = None,
    ) -> None:
        """Give a member a role.

        Calls `PUT /guilds/{guild_id}/members/{user_id}/roles/{role_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            role_id: The role ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "PUT",
                "/guilds/{guild_id}/members/{user_id}/roles/{role_id}",
                guild_id=guild_id,
                user_id=user_id,
                role_id=role_id,
            ),
            reason=reason,
        )

    async def remove_guild_member_role(
        self,
        guild_id: int | str,
        user_id: int | str,
        role_id: int | str,
        *,
        reason: str | None = None,
    ) -> None:
        """Take a role away from a member.

        Calls `DELETE /guilds/{guild_id}/members/{user_id}/roles/{role_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            role_id: The role ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/guilds/{guild_id}/members/{user_id}/roles/{role_id}",
                guild_id=guild_id,
                user_id=user_id,
                role_id=role_id,
            ),
            reason=reason,
        )

    async def kick_guild_member(
        self, guild_id: int | str, user_id: int | str, *, reason: str | None = None
    ) -> None:
        """Kick a member from a guild.

        Calls `DELETE /guilds/{guild_id}/members/{user_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/guilds/{guild_id}/members/{user_id}",
                guild_id=guild_id,
                user_id=user_id,
            ),
            reason=reason,
        )

    async def ban_guild_member(
        self,
        guild_id: int | str,
        user_id: int | str,
        *,
        ban_duration_seconds: int = 0,
        delete_message_days: int = 0,
        delete_message_seconds: int = 0,
        reason: str | None = None,
    ) -> None:
        """Ban a user from a guild.

        Calls `PUT /guilds/{guild_id}/bans/{user_id}`. Zero values are left out of the
        request.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            ban_duration_seconds: How long a temporary ban lasts. `0` is permanent.
            delete_message_days: Days of the user's messages to delete, 0 to 7.
            delete_message_seconds: Seconds of the user's messages to delete, 0 to
                604800.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {}
        if ban_duration_seconds > 0:
            payload["ban_duration_seconds"] = ban_duration_seconds
        if delete_message_days > 0:
            payload["delete_message_days"] = delete_message_days
        if delete_message_seconds > 0:
            payload["delete_message_seconds"] = delete_message_seconds
        await self.request(
            self._route(
                "PUT",
                "/guilds/{guild_id}/bans/{user_id}",
                guild_id=guild_id,
                user_id=user_id,
            ),
            json=payload if payload else None,
            reason=reason,
        )

    async def unban_guild_member(
        self, guild_id: int | str, user_id: int | str, *, reason: str | None = None
    ) -> None:
        """Lift a user's ban.

        Calls `DELETE /guilds/{guild_id}/bans/{user_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/guilds/{guild_id}/bans/{user_id}",
                guild_id=guild_id,
                user_id=user_id,
            ),
            reason=reason,
        )

    async def timeout_guild_member(
        self,
        guild_id: int | str,
        user_id: int | str,
        *,
        until: str | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Time out a member, or end their timeout.

        Calls `PATCH /guilds/{guild_id}/members/{user_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            until: When the timeout ends, as an ISO 8601 string, or `None` to end it.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw updated member payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {"communication_disabled_until": until}
        return await self.request(
            self._route(
                "PATCH",
                "/guilds/{guild_id}/members/{user_id}",
                guild_id=guild_id,
                user_id=user_id,
            ),
            json=payload,
            reason=reason,
        )

    async def modify_guild_member(
        self,
        guild_id: int | str,
        user_id: int | str,
        *,
        nick: str | None | UnsetType = UNSET,
        roles: list[int | str] | None = None,
        mute: bool | None = None,
        deaf: bool | None = None,
        channel_id: int | str | None | UnsetType = UNSET,
        communication_disabled_until: str | None | UnsetType = UNSET,
        reason: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Edit a guild member.

        Calls `PATCH /guilds/{guild_id}/members/{user_id}`.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.
            nick: The new nickname, or `None` to remove it.
            roles: The member's complete new role list.
            mute: Whether to server-mute the member in voice.
            deaf: Whether to server-deafen the member in voice.
            channel_id: The voice channel to move the member to, or `None` to disconnect
                them.
            communication_disabled_until: When a timeout ends, as an ISO 8601 string, or
                `None` to end it.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw updated member payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {}
        if not isinstance(nick, UnsetType):
            payload["nick"] = nick
        if roles is not None:
            payload["roles"] = [str(r) for r in roles]
        if mute is not None:
            payload["mute"] = mute
        if deaf is not None:
            payload["deaf"] = deaf
        if not isinstance(channel_id, UnsetType):
            payload["channel_id"] = str(channel_id) if channel_id is not None else None
        if not isinstance(communication_disabled_until, UnsetType):
            payload["communication_disabled_until"] = communication_disabled_until
        payload.update(kwargs)
        return await self.request(
            self._route(
                "PATCH",
                "/guilds/{guild_id}/members/{user_id}",
                guild_id=guild_id,
                user_id=user_id,
            ),
            json=payload,
            reason=reason,
        )

    async def create_guild_channel(
        self,
        guild_id: int | str,
        *,
        name: str,
        type: int = 0,
        topic: str | None = None,
        bitrate: int | None = None,
        user_limit: int | None = None,
        position: int | None = None,
        parent_id: int | str | None = None,
        nsfw: bool = False,
        reason: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Create a guild channel.

        Calls `POST /guilds/{guild_id}/channels`.

        Args:
            guild_id: The guild ID.
            name: The channel name.
            type: The channel type: 0 text, 2 voice, 4 category, 5 announcement, 15
                forum, 16 media or 998 link.
            topic: The channel topic.
            bitrate: The voice bitrate.
            user_limit: The voice user limit.
            position: Not supported; must be `None`. Reorder channels separately.
            parent_id: The category to put the channel in.
            nsfw: Whether the channel is NSFW.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw channel payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `type` isn't a guild channel type, a category was given a
                parent, or `position` was given.
        """
        if type not in (0, 2, 4, 5, 15, 16, 998):
            raise ValueError("Guild channel type must be 0, 2, 4, 5, 15, 16 or 998")
        if type == 4 and parent_id is not None:
            raise ValueError("A category cannot have a parent")
        payload: dict[str, Any] = {"name": name, "type": type, "nsfw": nsfw}
        if topic is not None:
            payload["topic"] = topic
        if bitrate is not None:
            payload["bitrate"] = bitrate
        if user_limit is not None:
            payload["user_limit"] = user_limit
        if position is not None:
            raise ValueError(
                "The position field is not supported by this channel operation"
            )
        if parent_id is not None:
            payload["parent_id"] = str(parent_id)
        payload.update(kwargs)
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/channels", guild_id=guild_id),
            json=payload,
            reason=reason,
            headers=_PERMISSION_FEATURE_HEADERS,
        )

    async def modify_channel(
        self,
        channel_id: int | str,
        *,
        name: str | None | UnsetType = UNSET,
        type: int | None = None,
        topic: str | None | UnsetType = UNSET,
        position: int | None = None,
        parent_id: int | str | None | UnsetType = UNSET,
        nsfw: bool | None | UnsetType = UNSET,
        reason: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Edit a channel or thread.

        Calls `PATCH /channels/{channel_id}`. Pass thread fields (`archived`, `locked`,
        `invitable`, `auto_archive_duration`) and the `default_*` thread settings
        through `kwargs`.

        Args:
            channel_id: The channel ID.
            name: The new name.
            type: The new type. Only text (0) and announcement (5) can switch.
            topic: The new topic, or `None` to clear it.
            position: Not supported; must be `None`. Reorder channels separately.
            parent_id: The new category, or `None` to remove it from one.
            nsfw: Whether the channel is NSFW.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw updated channel payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `type` isn't 0 or 5, or `position` was given.
        """
        payload: dict[str, Any] = {}
        if not isinstance(name, UnsetType):
            payload["name"] = name
        if type is not None:
            if int(type) not in (0, 5):
                raise ValueError(
                    "Only text (0) and announcement (5) channels can change type"
                )
            payload["type"] = int(type)
        if not isinstance(topic, UnsetType):
            payload["topic"] = topic
        if position is not None:
            raise ValueError(
                "The position field is not supported by this channel operation"
            )
        if not isinstance(parent_id, UnsetType):
            payload["parent_id"] = str(parent_id) if parent_id is not None else None
        if not isinstance(nsfw, UnsetType):
            payload["nsfw"] = nsfw
        payload.update(kwargs)
        return await self.request(
            self._route("PATCH", "/channels/{channel_id}", channel_id=channel_id),
            json=payload,
            reason=reason,
            headers=_PERMISSION_FEATURE_HEADERS,
        )

    async def delete_channel(
        self, channel_id: int | str, *, reason: str | None = None
    ) -> None:
        """Delete a channel or thread.

        Calls `DELETE /channels/{channel_id}`.

        Args:
            channel_id: The channel ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route("DELETE", "/channels/{channel_id}", channel_id=channel_id),
            reason=reason,
            headers=_THREADS_HEADERS,
        )

    async def edit_channel_permissions(
        self,
        channel_id: int | str,
        overwrite_id: int | str,
        *,
        allow: int | str | None | UnsetType = UNSET,
        deny: int | str | None | UnsetType = UNSET,
        type: int = 0,
    ) -> None:
        """Create or replace a channel permission overwrite.

        Calls `PUT /channels/{channel_id}/permissions/{overwrite_id}`.

        Args:
            channel_id: The channel ID.
            overwrite_id: The role or member ID the overwrite applies to.
            allow: The allowed permission bitfield. `None` or omitted means 0.
            deny: The denied permission bitfield. `None` or omitted means 0.
            type: `0` for a role overwrite, `1` for a member overwrite.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            TypeError: `type`, `allow` or `deny` isn't an integer.
            ValueError: `type` isn't 0 or 1, or a bitfield is negative or too big.
        """
        if isinstance(type, bool) or not isinstance(type, int):
            raise TypeError("Overwrite type must be an integer")
        if type not in (0, 1):
            raise ValueError("Overwrite type must be 0 for a role or 1 for a member")

        def validated_mask(value: int | str, name: str) -> str:
            if isinstance(value, bool):
                raise TypeError(f"{name} must be an integer permission mask")
            if isinstance(value, str):
                if not value.isdecimal():
                    raise ValueError(f"{name} must be an unsigned decimal integer")
                mask = int(value)
            elif isinstance(value, int):
                mask = int(value)
            else:
                raise TypeError(f"{name} must be an integer permission mask")
            maximum = (1 << 63) - 1
            if not 0 <= mask <= maximum:
                raise ValueError(f"{name} must be between 0 and {maximum}")
            return str(mask)

        payload: dict[str, Any] = {"type": type}
        if not isinstance(allow, UnsetType):
            payload["allow"] = (
                validated_mask(allow, "allow") if allow is not None else None
            )
        if not isinstance(deny, UnsetType):
            payload["deny"] = validated_mask(deny, "deny") if deny is not None else None
        await self.request(
            self._route(
                "PUT",
                "/channels/{channel_id}/permissions/{overwrite_id}",
                channel_id=channel_id,
                overwrite_id=overwrite_id,
            ),
            json=payload,
            headers=_PERMISSION_FEATURE_HEADERS,
        )

    async def delete_channel_permissions(
        self,
        channel_id: int | str,
        overwrite_id: int | str,
    ) -> None:
        """Remove a channel permission overwrite.

        Calls `DELETE /channels/{channel_id}/permissions/{overwrite_id}`. Removing an
        overwrite that doesn't exist succeeds.

        Args:
            channel_id: The channel ID.
            overwrite_id: The role or member ID the overwrite applies to.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/permissions/{overwrite_id}",
                channel_id=channel_id,
                overwrite_id=overwrite_id,
            ),
            headers=_PERMISSION_FEATURE_HEADERS,
        )

    async def start_thread_with_message(
        self,
        channel_id: int | str,
        message_id: int | str,
        *,
        name: str,
        auto_archive_duration: int | UnsetType = UNSET,
        rate_limit_per_user: int | None | UnsetType = UNSET,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Start a thread from a message.

        Calls `POST /channels/{channel_id}/messages/{message_id}/threads`. Creates a
        public thread, or an announcement thread in an announcement channel. The thread
        gets the message's ID.

        Args:
            channel_id: The text or announcement channel holding the message.
            message_id: The message to start the thread from.
            name: The thread name, 1 to 100 characters.
            auto_archive_duration: Minutes of inactivity before the thread archives: 60,
                1440, 4320 or 10080. Fluxer defaults to 4320.
            rate_limit_per_user: Slowmode in seconds, 0 to 21600. Defaults to the parent
                channel's.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw thread channel payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: An argument is outside the range above.
        """
        payload = _thread_fields(name, auto_archive_duration, rate_limit_per_user)
        return await self.request(
            self._route(
                "POST",
                "/channels/{channel_id}/messages/{message_id}/threads",
                channel_id=channel_id,
                message_id=message_id,
            ),
            json=payload,
            reason=reason,
            headers=_THREADS_HEADERS,
        )

    async def start_thread_without_message(
        self,
        channel_id: int | str,
        *,
        name: str,
        type: int,
        auto_archive_duration: int | UnsetType = UNSET,
        invitable: bool | UnsetType = UNSET,
        rate_limit_per_user: int | None | UnsetType = UNSET,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Start a thread in a text or announcement channel.

        Calls `POST /channels/{channel_id}/threads`.

        Args:
            channel_id: The channel ID.
            name: The thread name, 1 to 100 characters.
            type: The thread channel type (10, 11 or 12).
            auto_archive_duration: Minutes of inactivity before the thread archives: 60,
                1440, 4320 or 10080. Fluxer defaults to 4320.
            invitable: Whether non-moderators can add members. Private threads only.
            rate_limit_per_user: Slowmode in seconds, 0 to 21600. Defaults to the parent
                channel's.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw thread channel payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: An argument is outside the range above.
        """
        payload = _thread_fields(name, auto_archive_duration, rate_limit_per_user)
        payload["type"] = int(type)
        if not isinstance(invitable, UnsetType):
            payload["invitable"] = invitable
        return await self.request(
            self._route(
                "POST", "/channels/{channel_id}/threads", channel_id=channel_id
            ),
            json=payload,
            reason=reason,
            headers=_THREADS_HEADERS,
        )

    async def start_forum_post(
        self,
        channel_id: int | str,
        *,
        name: str,
        content: str | None = None,
        embeds: list[Any] | None = None,
        files: list[Any] | None = None,
        sticker_ids: list[int | str] | None = None,
        allowed_mentions: Any | None = None,
        flags: int | None = None,
        applied_tags: list[int | str] | None = None,
        auto_archive_duration: int | UnsetType = UNSET,
        rate_limit_per_user: int | None | UnsetType = UNSET,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Create a post in a forum or media channel.

        Calls `POST /channels/{channel_id}/threads`. With `files` the request is sent as
        multipart form data.

        Args:
            channel_id: The forum or media channel.
            name: The post title, 1 to 100 characters.
            content: The text of the first message.
            embeds: Embeds of the first message, as `Embed` objects or dicts.
            files: Files to upload, as `File.to_dict()` dicts.
            sticker_ids: Stickers for the first message, at most 3.
            allowed_mentions: The mention policy, merged over the client default.
            flags: Message flags for the first message.
            applied_tags: Forum tag IDs to apply, at most 5.
            auto_archive_duration: Minutes of inactivity before the thread archives: 60,
                1440, 4320 or 10080. Fluxer defaults to 4320.
            rate_limit_per_user: Slowmode in seconds, 0 to 21600. Defaults to the
                channel's `default_thread_rate_limit_per_user`.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw thread payload, with the first message under `message`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: An argument is outside the range above.
        """
        payload = _thread_fields(name, auto_archive_duration, rate_limit_per_user)
        message: dict[str, Any] = {}
        if content is not None:
            message["content"] = content
        if embeds is not None:
            message["embeds"] = [_payload_value(e) for e in embeds]
        if sticker_ids is not None:
            message["sticker_ids"] = [str(sticker_id) for sticker_id in sticker_ids]
        if flags is not None:
            message["flags"] = flags
        mentions = _resolve_allowed_mentions(
            UNSET if allowed_mentions is None else allowed_mentions,
            self._default_allowed_mentions(),
        )
        if not isinstance(mentions, UnsetType):
            message["allowed_mentions"] = mentions
        if files:
            message["attachments"] = [
                {
                    "id": i,
                    "filename": item["filename"],
                    **(
                        {"description": item["description"]}
                        if item.get("description") is not None
                        else {}
                    ),
                }
                for i, item in enumerate(files)
            ]
        payload["message"] = message
        if applied_tags is not None:
            payload["applied_tags"] = [str(tag) for tag in applied_tags]
        route = self._route(
            "POST", "/channels/{channel_id}/threads", channel_id=channel_id
        )
        if files:
            encoded = json_mod.dumps(payload)
            parts = [(item["filename"], bytes(item["data"])) for item in files]

            def build() -> aiohttp.FormData:
                form = aiohttp.FormData()
                form.add_field("payload_json", encoded, content_type="application/json")
                for i, (filename, data) in enumerate(parts):
                    form.add_field(f"files[{i}]", data, filename=filename)
                return form

            return await self.request(
                route, data=build, reason=reason, headers=_THREADS_HEADERS
            )
        return await self.request(
            route, json=payload, reason=reason, headers=_THREADS_HEADERS
        )

    async def create_forum_tag(
        self,
        channel_id: int | str,
        tag: dict[str, Any],
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Add a tag to a forum or media channel.

        Calls `POST /channels/{channel_id}/tags`.

        Args:
            channel_id: The forum or media channel.
            tag: The tag: `name` and optionally `moderated`, `emoji_id` and
                `emoji_name`. Any `id` key is dropped.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw updated channel payload, with its `available_tags`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        body = {key: value for key, value in tag.items() if key != "id"}
        return await self.request(
            self._route("POST", "/channels/{channel_id}/tags", channel_id=channel_id),
            json=body,
            reason=reason,
            headers=_THREADS_HEADERS,
        )

    async def modify_forum_tag(
        self,
        channel_id: int | str,
        tag_id: int | str,
        tag: dict[str, Any],
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Replace a forum tag.

        Calls `PUT /channels/{channel_id}/tags/{tag_id}`. Fields left out of `tag` are
        reset, not kept.

        Args:
            channel_id: The forum or media channel.
            tag_id: The forum tag ID.
            tag: The tag: `name` and optionally `moderated`, `emoji_id` and
                `emoji_name`. Any `id` key is dropped.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw updated channel payload, with its `available_tags`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        body = {key: value for key, value in tag.items() if key != "id"}
        return await self.request(
            self._route(
                "PUT",
                "/channels/{channel_id}/tags/{tag_id}",
                channel_id=channel_id,
                tag_id=tag_id,
            ),
            json=body,
            reason=reason,
            headers=_THREADS_HEADERS,
        )

    async def delete_forum_tag(
        self,
        channel_id: int | str,
        tag_id: int | str,
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Remove a forum tag.

        Calls `DELETE /channels/{channel_id}/tags/{tag_id}`.

        Args:
            channel_id: The forum or media channel.
            tag_id: The forum tag ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw updated channel payload, with its `available_tags`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/tags/{tag_id}",
                channel_id=channel_id,
                tag_id=tag_id,
            ),
            reason=reason,
            headers=_THREADS_HEADERS,
        )

    async def crosspost_message(
        self, channel_id: int | str, message_id: int | str
    ) -> dict[str, Any]:
        """Publish an announcement channel message to the channels that follow it.

        Calls `POST /channels/{channel_id}/messages/{message_id}/crosspost`.

        Args:
            channel_id: The announcement channel.
            message_id: The message ID.

        Returns:
            The raw message payload, now with the `CROSSPOSTED` flag.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "POST",
                "/channels/{channel_id}/messages/{message_id}/crosspost",
                channel_id=channel_id,
                message_id=message_id,
            )
        )

    async def get_crosspost_source(
        self, channel_id: int | str, message_id: int | str
    ) -> dict[str, Any]:
        """Get where a published message copy came from.

        Calls `GET /channels/{channel_id}/messages/{message_id}/crosspost-source`.

        Args:
            channel_id: The channel holding the copy.
            message_id: A message with the `IS_CROSSPOST` flag, or a
                `CHANNEL_FOLLOW_ADD` message.

        Returns:
            The raw crosspost source payload, including the source `guild`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "GET",
                "/channels/{channel_id}/messages/{message_id}/crosspost-source",
                channel_id=channel_id,
                message_id=message_id,
            )
        )

    async def follow_channel(
        self,
        channel_id: int | str,
        webhook_channel_id: int | str,
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Follow an announcement channel into another channel.

        Calls `POST /channels/{channel_id}/followers`.

        Args:
            channel_id: The announcement channel to follow.
            webhook_channel_id: The guild text channel that receives the posts.
            reason: The audit log reason, recorded in the following guild.

        Returns:
            A raw payload with `channel_id` and the created `webhook_id`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "POST", "/channels/{channel_id}/followers", channel_id=channel_id
            ),
            json={"webhook_channel_id": str(webhook_channel_id)},
            reason=reason,
        )

    async def get_channel_follower_stats(self, channel_id: int | str) -> dict[str, Any]:
        """Get how many channels and guilds follow an announcement channel.

        Calls `GET /channels/{channel_id}/follower-stats`.

        Args:
            channel_id: The channel ID.

        Returns:
            A raw payload with `channel_count` and `guild_count`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "GET", "/channels/{channel_id}/follower-stats", channel_id=channel_id
            )
        )

    async def search_threads(
        self,
        channel_id: int | str,
        *,
        name: str | None = None,
        tag_ids: list[int | str] | None = None,
        tag_setting: str | None = None,
        archived: bool | None = None,
        sort_by: str | None = None,
        sort_order: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        max_id: int | str | None = None,
        min_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Search a channel's threads or forum posts.

        Calls `GET /channels/{channel_id}/threads/search`.

        Args:
            channel_id: The channel ID.
            name: Text to match in thread names, at most 100 characters.
            tag_ids: Forum tag IDs to filter by, at most 20.
            tag_setting: `match_some` or `match_all`. Defaults to the channel's setting.
            archived: `True` for only archived threads, `False` for only active.
            sort_by: `last_message_time`, `archive_time`, `relevance` or
                `creation_time`.
            sort_order: `asc` or `desc`.
            limit: Threads per page, 1 to 25.
            offset: Threads to skip, 0 to 9975.
            max_id: Only return threads with a lower ID.
            min_id: Only return threads with a higher ID.

        Returns:
            The raw search payload, or a `SEARCH_INDEX_NOT_READY` body (status 202)
            while the guild's thread index is built.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `limit` is outside 1 to 25.
        """
        params: list[tuple[str, Any]] = []
        if name is not None:
            params.append(("name", name))
        for tag in tag_ids or ():
            params.append(("tag", str(tag)))
        if tag_setting is not None:
            params.append(("tag_setting", tag_setting))
        if archived is not None:
            params.append(("archived", "true" if archived else "false"))
        if sort_by is not None:
            params.append(("sort_by", sort_by))
        if sort_order is not None:
            params.append(("sort_order", sort_order))
        if limit is not None:
            if not 1 <= limit <= 25:
                raise ValueError("Thread search returns 1 to 25 threads per page")
            params.append(("limit", limit))
        if offset is not None:
            params.append(("offset", offset))
        if max_id is not None:
            params.append(("max_id", str(max_id)))
        if min_id is not None:
            params.append(("min_id", str(min_id)))
        return await self.request(
            self._route(
                "GET", "/channels/{channel_id}/threads/search", channel_id=channel_id
            ),
            params=params or None,
            headers=_THREADS_HEADERS,
        )

    async def get_forum_post_data(
        self, channel_id: int | str, thread_ids: list[int | str]
    ) -> dict[str, Any]:
        """Get the owner and first message of several forum posts.

        Calls `POST /channels/{channel_id}/post-data`.

        Args:
            channel_id: The forum or media channel.
            thread_ids: 1 to 100 post IDs.

        Returns:
            A raw payload whose `threads` maps each post ID to its `owner` and
            `first_message`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `thread_ids` doesn't hold 1 to 100 IDs.
        """
        if not 1 <= len(thread_ids) <= 100:
            raise ValueError("Post data takes 1 to 100 post IDs")
        return await self.request(
            self._route(
                "POST", "/channels/{channel_id}/post-data", channel_id=channel_id
            ),
            json={"thread_ids": [str(item) for item in thread_ids]},
            headers=_THREADS_HEADERS,
        )

    async def join_thread(self, channel_id: int | str) -> None:
        """Join a thread.

        Calls `PUT /channels/{channel_id}/thread-members/@me`.

        Args:
            channel_id: The thread ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "PUT",
                "/channels/{channel_id}/thread-members/@me",
                channel_id=channel_id,
            ),
            headers=_THREADS_HEADERS,
        )

    async def leave_thread(self, channel_id: int | str) -> None:
        """Leave a thread.

        Calls `DELETE /channels/{channel_id}/thread-members/@me`.

        Args:
            channel_id: The thread ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/thread-members/@me",
                channel_id=channel_id,
            ),
            headers=_THREADS_HEADERS,
        )

    async def add_thread_member(
        self, channel_id: int | str, user_id: int | str
    ) -> None:
        """Add a user to a thread.

        Calls `PUT /channels/{channel_id}/thread-members/{user_id}`.

        Args:
            channel_id: The thread ID.
            user_id: The user ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "PUT",
                "/channels/{channel_id}/thread-members/{user_id}",
                channel_id=channel_id,
                user_id=user_id,
            ),
            headers=_THREADS_HEADERS,
        )

    async def remove_thread_member(
        self, channel_id: int | str, user_id: int | str
    ) -> None:
        """Remove a user from a thread.

        Calls `DELETE /channels/{channel_id}/thread-members/{user_id}`.

        Args:
            channel_id: The thread ID.
            user_id: The user ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/thread-members/{user_id}",
                channel_id=channel_id,
                user_id=user_id,
            ),
            headers=_THREADS_HEADERS,
        )

    async def get_thread_member(
        self,
        channel_id: int | str,
        user_id: int | str,
        *,
        with_member: bool = False,
    ) -> dict[str, Any]:
        """Get one member of a thread. Bots only.

        Calls `GET /channels/{channel_id}/thread-members/{user_id}`.

        Args:
            channel_id: The thread ID.
            user_id: The user ID.
            with_member: Whether to include the guild member object.

        Returns:
            The raw thread member payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "GET",
                "/channels/{channel_id}/thread-members/{user_id}",
                channel_id=channel_id,
                user_id=user_id,
            ),
            params={"with_member": "true"} if with_member else None,
            headers=_THREADS_HEADERS,
        )

    async def get_thread_members(
        self,
        channel_id: int | str,
        *,
        with_member: bool = False,
        after: int | str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get one page of a thread's members, in ascending user ID order. Bots only.

        Calls `GET /channels/{channel_id}/thread-members`.

        Args:
            channel_id: The thread ID.
            with_member: Whether to include each guild member object.
            after: Only return members with a higher user ID.
            limit: Members per page, 1 to 100.

        Returns:
            A list of raw thread member payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `limit` is outside 1 to 100.
        """
        if not 1 <= limit <= 100:
            raise ValueError("Thread member lists accept a page of 1 to 100 members")
        params: dict[str, Any] = {"limit": limit}
        if with_member:
            params["with_member"] = "true"
        if after is not None:
            params["after"] = str(after)
        return await self.request(
            self._route(
                "GET", "/channels/{channel_id}/thread-members", channel_id=channel_id
            ),
            params=params,
            headers=_THREADS_HEADERS,
        )

    async def get_active_threads(self, guild_id: int | str) -> dict[str, Any]:
        """List a guild's active threads, newest first. Bots only.

        Calls `GET /guilds/{guild_id}/threads/active`.

        Args:
            guild_id: The guild ID.

        Returns:
            A raw payload with `threads` and the bot's thread `members`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/threads/active", guild_id=guild_id),
            headers=_THREADS_HEADERS,
        )

    async def get_public_archived_threads(
        self,
        channel_id: int | str,
        *,
        before: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Get one page of a channel's archived public threads, latest archived first.

        Calls `GET /channels/{channel_id}/threads/archived/public`.

        Args:
            channel_id: The parent channel.
            before: An ISO 8601 archive timestamp; only threads archived before it are
                returned.
            limit: Threads per page, 2 to 100.

        Returns:
            A raw payload with `threads`, `members` and `has_more`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `limit` is outside 2 to 100.
        """
        return await self.request(
            self._route(
                "GET",
                "/channels/{channel_id}/threads/archived/public",
                channel_id=channel_id,
            ),
            params=_archived_page_params(before, limit),
            headers=_THREADS_HEADERS,
        )

    async def get_private_archived_threads(
        self,
        channel_id: int | str,
        *,
        before: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Get one page of a channel's archived private threads, latest archived first.

        Calls `GET /channels/{channel_id}/threads/archived/private`. Needs permission to
        manage threads.

        Args:
            channel_id: The parent channel.
            before: An ISO 8601 archive timestamp; only threads archived before it are
                returned.
            limit: Threads per page, 2 to 100.

        Returns:
            A raw payload with `threads`, `members` and `has_more`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `limit` is outside 2 to 100.
        """
        return await self.request(
            self._route(
                "GET",
                "/channels/{channel_id}/threads/archived/private",
                channel_id=channel_id,
            ),
            params=_archived_page_params(before, limit),
            headers=_THREADS_HEADERS,
        )

    async def get_joined_private_archived_threads(
        self,
        channel_id: int | str,
        *,
        before: int | str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Get one page of archived private threads the current account joined.

        Calls `GET /channels/{channel_id}/users/@me/threads/archived/private`. Newest
        thread first.

        Args:
            channel_id: The parent channel.
            before: Only return threads with a lower ID.
            limit: Threads per page, 2 to 100.

        Returns:
            A raw payload with `threads`, `members` and `has_more`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `limit` is outside 2 to 100.
        """
        return await self.request(
            self._route(
                "GET",
                "/channels/{channel_id}/users/@me/threads/archived/private",
                channel_id=channel_id,
            ),
            params=_archived_page_params(
                str(before) if before is not None else None, limit
            ),
            headers=_THREADS_HEADERS,
        )

    async def modify_current_user(
        self,
        *,
        username: str | None = None,
        avatar: bytes | None | UnsetType = UNSET,
        banner: bytes | None | UnsetType = UNSET,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Edit the current account.

        Calls `PATCH /users/@me`.

        Args:
            username: The new username.
            avatar: PNG, JPEG or GIF bytes for a new avatar, or `None` to remove it.
                Leave it out to keep it.
            banner: PNG, JPEG or GIF bytes for a new banner, or `None` to remove it.
                Leave it out to keep it.
            **kwargs: Other body fields, sent as given.

        Returns:
            The raw updated user payload.

        Raises:
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {}
        if username is not None:
            payload["username"] = username
        if not isinstance(avatar, UnsetType):
            if avatar is None:
                payload["avatar"] = None
            else:
                image_data = base64.b64encode(avatar).decode("ascii")
                if avatar.startswith(b"\x89PNG"):
                    mime_type = "image/png"
                elif avatar.startswith(b"\xff\xd8\xff"):
                    mime_type = "image/jpeg"
                elif avatar.startswith(b"GIF89a") or avatar.startswith(b"GIF87a"):
                    mime_type = "image/gif"
                else:
                    mime_type = "image/png"
                payload["avatar"] = f"data:{mime_type};base64,{image_data}"
        if not isinstance(banner, UnsetType):
            if banner is None:
                payload["banner"] = None
            else:
                image_data = base64.b64encode(banner).decode("ascii")
                if banner.startswith(b"\x89PNG"):
                    mime_type = "image/png"
                elif banner.startswith(b"\xff\xd8\xff"):
                    mime_type = "image/jpeg"
                elif banner.startswith(b"GIF89a") or banner.startswith(b"GIF87a"):
                    mime_type = "image/gif"
                else:
                    mime_type = "image/png"
                payload["banner"] = f"data:{mime_type};base64,{image_data}"
        payload.update(kwargs)
        return await self.request(self._route("PATCH", "/users/@me"), json=payload)

    async def get_guild_emojis(self, guild_id: int | str) -> list[dict[str, Any]]:
        """List a guild's custom emojis.

        Calls `GET /guilds/{guild_id}/emojis`.

        Args:
            guild_id: The guild ID.

        Returns:
            A list of raw emoji payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/emojis", guild_id=guild_id)
        )

    async def get_guild_emoji(
        self, guild_id: int | str, emoji_id: int | str
    ) -> dict[str, Any]:
        """Get one custom emoji of a guild.

        Fluxer has no single-emoji route, so this lists the guild's emojis with
        `get_guild_emojis()` and picks the match.

        Args:
            guild_id: The guild ID.
            emoji_id: The emoji ID.

        Returns:
            The raw emoji payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: The guild or the emoji doesn't exist.
            HTTPException: The request failed.
        """
        for item in await self.get_guild_emojis(guild_id):
            if str(item["id"]) == str(emoji_id):
                return item
        raise NotFound(404, "UNKNOWN_EMOJI", "Expression not found in guild")

    async def create_guild_emoji(
        self,
        guild_id: int | str,
        *,
        name: str,
        image: bytes,
        roles: list[int | str] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Create a custom emoji.

        Calls `POST /guilds/{guild_id}/emojis`.

        Args:
            guild_id: The guild ID.
            name: The emoji name.
            image: PNG, JPEG or GIF bytes.
            roles: Must be empty; Fluxer has no role-restricted emojis.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Returns:
            The raw emoji payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `roles` isn't empty.
        """
        image_data = base64.b64encode(image).decode("ascii")
        if image.startswith(b"\x89PNG"):
            mime_type = "image/png"
        elif image.startswith(b"\xff\xd8\xff"):
            mime_type = "image/jpeg"
        elif image.startswith(b"GIF89a") or image.startswith(b"GIF87a"):
            mime_type = "image/gif"
        else:
            mime_type = "image/png"
        payload: dict[str, Any] = {
            "name": name,
            "image": f"data:{mime_type};base64,{image_data}",
        }
        if roles:
            raise ValueError("Fluxer does not support expression role restrictions")
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/emojis", guild_id=guild_id),
            json=payload,
            reason=reason,
        )

    async def delete_guild_emoji(
        self, guild_id: int | str, emoji_id: int | str, *, reason: str | None = None
    ) -> None:
        """Delete a custom emoji.

        Calls `DELETE /guilds/{guild_id}/emojis/{emoji_id}`.

        Args:
            guild_id: The guild ID.
            emoji_id: The emoji ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/guilds/{guild_id}/emojis/{emoji_id}",
                guild_id=guild_id,
                emoji_id=emoji_id,
            ),
            reason=reason,
        )

    async def get_guild_stickers(self, guild_id: int | str) -> list[dict[str, Any]]:
        """List a guild's stickers.

        Calls `GET /guilds/{guild_id}/stickers`.

        Args:
            guild_id: The guild ID.

        Returns:
            A list of raw sticker payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/stickers", guild_id=guild_id)
        )

    async def get_guild_sticker(
        self, guild_id: int | str, sticker_id: int | str
    ) -> dict[str, Any]:
        """Get one sticker of a guild.

        Fluxer has no single-sticker route, so this lists the guild's stickers with
        `get_guild_stickers()` and picks the match.

        Args:
            guild_id: The guild ID.
            sticker_id: The sticker ID.

        Returns:
            The raw sticker payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: The guild or the sticker doesn't exist.
            HTTPException: The request failed.
        """
        for item in await self.get_guild_stickers(guild_id):
            if str(item["id"]) == str(sticker_id):
                return item
        raise NotFound(404, "UNKNOWN_STICKER", "Expression not found in guild")

    async def create_guild_sticker(
        self,
        guild_id: int | str,
        *,
        name: str,
        image: bytes,
        roles: list[int | str] | None = None,
        reason: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a sticker.

        Calls `POST /guilds/{guild_id}/stickers`.

        Args:
            guild_id: The guild ID.
            name: The sticker name.
            image: PNG, JPEG or GIF bytes.
            roles: Must be empty; Fluxer has no role-restricted stickers.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.
            description: The sticker description.
            tags: Search tags for the sticker.

        Returns:
            The raw sticker payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `roles` isn't empty.
        """
        image_data = base64.b64encode(image).decode("ascii")
        if image.startswith(b"\x89PNG"):
            mime_type = "image/png"
        elif image.startswith(b"\xff\xd8\xff"):
            mime_type = "image/jpeg"
        elif image.startswith(b"GIF89a") or image.startswith(b"GIF87a"):
            mime_type = "image/gif"
        else:
            mime_type = "image/png"
        payload: dict[str, Any] = {
            "name": name,
            "image": f"data:{mime_type};base64,{image_data}",
        }
        if roles:
            raise ValueError("Fluxer does not support expression role restrictions")
        payload["description"] = description
        payload["tags"] = tags or []
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/stickers", guild_id=guild_id),
            json=payload,
            reason=reason,
        )

    async def delete_guild_sticker(
        self, guild_id: int | str, sticker_id: int | str, *, reason: str | None = None
    ) -> None:
        """Delete a sticker.

        Calls `DELETE /guilds/{guild_id}/stickers/{sticker_id}`.

        Args:
            guild_id: The guild ID.
            sticker_id: The sticker ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/guilds/{guild_id}/stickers/{sticker_id}",
                guild_id=guild_id,
                sticker_id=sticker_id,
            ),
            reason=reason,
        )

    async def get_guild_discovery_status(self, guild_id: int | str) -> dict[str, Any]:
        """Get a guild's discovery eligibility and application.

        Calls `GET /guilds/{guild_id}/discovery`.

        Args:
            guild_id: The guild ID.

        Returns:
            The raw discovery status payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/discovery", guild_id=guild_id)
        )

    async def apply_for_guild_discovery(
        self, guild_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Apply for a guild to be listed in discovery.

        Calls `POST /guilds/{guild_id}/discovery`.

        Args:
            guild_id: The guild ID.
            **payload: Body fields: `description`, `category_type`, `primary_language`
                and `custom_tags` (at most 10).

        Returns:
            The raw discovery application payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/discovery", guild_id=guild_id),
            json=payload,
        )

    async def edit_guild_discovery_application(
        self, guild_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Edit a guild's discovery application.

        Calls `PATCH /guilds/{guild_id}/discovery`.

        Args:
            guild_id: The guild ID.
            **payload: Body fields: `description`, `category_type`, `primary_language`
                and `custom_tags` (at most 10).

        Returns:
            The raw discovery application payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("PATCH", "/guilds/{guild_id}/discovery", guild_id=guild_id),
            json=payload,
        )

    async def apply_for_discovery(
        self, guild_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Apply for discovery. Alias of `apply_for_guild_discovery()`.

        Args:
            guild_id: The guild ID.
            **payload: Body fields: `description`, `category_type`, `primary_language`
                and `custom_tags` (at most 10).

        Returns:
            The raw discovery application payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.apply_for_guild_discovery(guild_id, **payload)

    async def edit_discovery_application(
        self, guild_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Edit a discovery application. Alias of `edit_guild_discovery_application()`.

        Args:
            guild_id: The guild ID.
            **payload: Body fields: `description`, `category_type`, `primary_language`
                and `custom_tags` (at most 10).

        Returns:
            The raw discovery application payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.edit_guild_discovery_application(guild_id, **payload)

    async def withdraw_discovery_application(self, guild_id: int | str) -> None:
        """Withdraw a guild's discovery application or listing.

        Calls `DELETE /guilds/{guild_id}/discovery`.

        Args:
            guild_id: The guild ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route("DELETE", "/guilds/{guild_id}/discovery", guild_id=guild_id)
        )

    async def join_discovery_guild(self, guild_id: int | str) -> None:
        """Join a guild listed in discovery.

        Calls `POST /discovery/guilds/{guild_id}/join`.

        Args:
            guild_id: The guild ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/discovery/guilds/{guild_id}/join", guild_id=guild_id)
        )

    async def get_guild_vanity_url(self, guild_id: int | str) -> dict[str, Any]:
        """Get a guild's vanity invite.

        Calls `GET /guilds/{guild_id}/vanity-url`.

        Args:
            guild_id: The guild ID.

        Returns:
            A raw payload with `code` and `uses`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/vanity-url", guild_id=guild_id)
        )

    async def update_guild_vanity_url(
        self, guild_id: int | str, code: str
    ) -> dict[str, Any]:
        """Set a guild's vanity invite code.

        Calls `PATCH /guilds/{guild_id}/vanity-url`.

        Args:
            guild_id: The guild ID.
            code: The new code: 2 to 32 letters, digits and hyphens.

        Returns:
            A raw payload with the new `code`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("PATCH", "/guilds/{guild_id}/vanity-url", guild_id=guild_id),
            json={"code": code},
        )

    async def transfer_guild_ownership(
        self, guild_id: int | str, new_owner_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Give guild ownership to another member.

        Calls `POST /guilds/{guild_id}/transfer-ownership`.

        Args:
            guild_id: The guild ID.
            new_owner_id: The member who becomes owner.
            **payload: Other body fields, such as `password`.

        Returns:
            The raw guild payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload["new_owner_id"] = str(new_owner_id)
        return await self.request(
            self._route(
                "POST", "/guilds/{guild_id}/transfer-ownership", guild_id=guild_id
            ),
            json=payload,
        )

    async def bulk_create_guild_emojis(
        self, guild_id: int | str, emojis: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Create up to 50 custom emojis in one request.

        Calls `POST /guilds/{guild_id}/emojis/bulk`.

        Args:
            guild_id: The guild ID.
            emojis: The emoji objects to create, 1 to 50.

        Returns:
            A raw payload with `success` and `failed` lists.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/emojis/bulk", guild_id=guild_id),
            json={"emojis": emojis},
        )

    async def bulk_create_guild_stickers(
        self, guild_id: int | str, stickers: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Create up to 50 stickers in one request.

        Calls `POST /guilds/{guild_id}/stickers/bulk`.

        Args:
            guild_id: The guild ID.
            stickers: The sticker objects to create, 1 to 50.

        Returns:
            A raw payload with `success` and `failed` lists.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/stickers/bulk", guild_id=guild_id),
            json={"stickers": stickers},
        )

    async def clone_guild_emoji(
        self, guild_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Copy a custom emoji from another guild into this one.

        Calls `POST /guilds/{guild_id}/emojis/clone`.

        Args:
            guild_id: The guild ID.
            **payload: Body fields, such as `source_emoji_id`.

        Returns:
            The raw emoji payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/emojis/clone", guild_id=guild_id),
            json=payload,
        )

    async def clone_guild_sticker(
        self, guild_id: int | str, **payload: Any
    ) -> dict[str, Any]:
        """Copy a sticker from another guild into this one.

        Calls `POST /guilds/{guild_id}/stickers/clone`.

        Args:
            guild_id: The guild ID.
            **payload: Body fields, such as `source_sticker_id`.

        Returns:
            The raw sticker payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("POST", "/guilds/{guild_id}/stickers/clone", guild_id=guild_id),
            json=payload,
        )

    async def get_guild_webhooks(self, guild_id: int | str) -> list[dict[str, Any]]:
        """List a guild's webhooks.

        Calls `GET /guilds/{guild_id}/webhooks`.

        Args:
            guild_id: The guild ID.

        Returns:
            A list of raw webhook payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/guilds/{guild_id}/webhooks", guild_id=guild_id)
        )

    async def get_channel_webhooks(self, channel_id: int | str) -> list[dict[str, Any]]:
        """List a channel's webhooks.

        Calls `GET /channels/{channel_id}/webhooks`.

        Args:
            channel_id: The channel ID.

        Returns:
            A list of raw webhook payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/channels/{channel_id}/webhooks", channel_id=channel_id)
        )

    async def create_webhook(
        self, channel_id: int | str, *, name: str, avatar: str | None = None
    ) -> dict[str, Any]:
        """Create a webhook in a channel.

        Calls `POST /channels/{channel_id}/webhooks`.

        Args:
            channel_id: The channel ID.
            name: The webhook name.
            avatar: The avatar as a base64 data URI.

        Returns:
            The raw webhook payload, including its `token`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {"name": name}
        if avatar is not None:
            payload["avatar"] = avatar
        return await self.request(
            self._route(
                "POST", "/channels/{channel_id}/webhooks", channel_id=channel_id
            ),
            json=payload,
        )

    async def get_webhook(self, webhook_id: int | str) -> dict[str, Any]:
        """Get a webhook.

        Calls `GET /webhooks/{webhook_id}`.

        Args:
            webhook_id: The webhook ID.

        Returns:
            The raw webhook payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/webhooks/{webhook_id}", webhook_id=webhook_id)
        )

    async def get_webhook_with_token(
        self, webhook_id: int | str, token: str
    ) -> dict[str, Any]:
        """Get a webhook using its token instead of account authorization.

        Calls `GET /webhooks/{webhook_id}/{token}`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.

        Returns:
            The raw webhook payload.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "GET",
                "/webhooks/{webhook_id}/{token}",
                webhook_id=webhook_id,
                token=token,
            )
        )

    async def modify_webhook(
        self,
        webhook_id: int | str,
        *,
        name: str | None = None,
        avatar: str | None | UnsetType = UNSET,
        channel_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Edit a webhook.

        Calls `PATCH /webhooks/{webhook_id}`.

        Args:
            webhook_id: The webhook ID.
            name: The new name.
            avatar: The new avatar as a base64 data URI, or `None` to remove it. Leave
                it out to keep it.
            channel_id: The channel to move the webhook to.

        Returns:
            The raw updated webhook payload.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        payload: dict[str, Any] = {}
        if name is not None:
            payload["name"] = name
        if not isinstance(avatar, UnsetType):
            payload["avatar"] = avatar
        if channel_id is not None:
            payload["channel_id"] = str(channel_id) if channel_id is not None else None
        return await self.request(
            self._route("PATCH", "/webhooks/{webhook_id}", webhook_id=webhook_id),
            json=payload,
        )

    async def modify_webhook_with_token(
        self,
        webhook_id: int | str,
        token: str,
        *,
        name: str | None = None,
        avatar: str | None | UnsetType = UNSET,
        channel_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Edit a webhook using its token.

        Calls `PATCH /webhooks/{webhook_id}/{token}`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            name: The new name.
            avatar: The new avatar as a base64 data URI, or `None` to remove it. Leave
                it out to keep it.
            channel_id: Must be `None`; a token can't move the webhook.

        Returns:
            The raw updated webhook payload.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
            ValueError: `channel_id` was given.
        """
        payload: dict[str, Any] = {}
        if name is not None:
            payload["name"] = name
        if not isinstance(avatar, UnsetType):
            payload["avatar"] = avatar
        if channel_id is not None:
            raise ValueError("Token-only webhooks cannot move channels")
        return await self.request(
            self._route(
                "PATCH",
                "/webhooks/{webhook_id}/{token}",
                webhook_id=webhook_id,
                token=token,
            ),
            json=payload,
        )

    async def delete_webhook(
        self, webhook_id: int | str, *, reason: str | None = None
    ) -> None:
        """Delete a webhook.

        Calls `DELETE /webhooks/{webhook_id}`.

        Args:
            webhook_id: The webhook ID.
            reason: The audit log reason, sent as `X-Audit-Log-Reason`.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route("DELETE", "/webhooks/{webhook_id}", webhook_id=webhook_id),
            reason=reason,
        )

    async def delete_webhook_with_token(
        self, webhook_id: int | str, token: str
    ) -> None:
        """Delete a webhook using its token.

        Calls `DELETE /webhooks/{webhook_id}/{token}`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/webhooks/{webhook_id}/{token}",
                webhook_id=webhook_id,
                token=token,
            )
        )

    async def execute_webhook(
        self,
        webhook_id: int | str,
        token: str,
        *,
        content: str | None = None,
        embeds: list[dict[str, Any]] | None = None,
        username: str | None = None,
        avatar_url: str | None = None,
        wait: bool = False,
        files: list[dict[str, Any]] | None = None,
        allowed_mentions: Any | None = None,
        message_reference: Any | None = None,
        flags: int | None = None,
        nonce: str | int | None = None,
        favorite_meme_id: int | str | None = None,
        sticker_ids: list[int | str] | None = None,
        tts: bool | None = None,
        thread_id: int | str | None = None,
        thread_name: str | None = None,
        applied_tags: list[int | str] | None = None,
    ) -> dict[str, Any] | None:
        """Send a message through a webhook.

        Calls `POST /webhooks/{webhook_id}/{token}`. With `files` the request is sent as
        multipart form data.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            content: The message text.
            embeds: Embeds, as dicts.
            username: Overrides the webhook's name for this message.
            avatar_url: Overrides the webhook's avatar for this message.
            wait: Whether to wait for the message and return it.
            files: Files to upload, as `File.to_dict()` dicts.
            allowed_mentions: The mention policy, merged over the client default.
            message_reference: The message to reply to or forward, as a dict or an
                object with `to_dict()`.
            flags: The message flags bitfield.
            nonce: A client value Fluxer echoes back on the created message.
            favorite_meme_id: A saved meme of the current user to attach.
            sticker_ids: The IDs of stickers to send, at most 3.
            tts: Whether to send the message as text-to-speech.
            thread_id: A thread in the webhook's channel to post in.
            thread_name: Creates a forum post with this title (forum or media webhooks).
            applied_tags: Tag IDs for the new forum post, at most 5.

        Returns:
            The raw message payload when `wait` is true, otherwise `None`.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "POST", "/webhooks/{webhook_id}/{token}", webhook_id=webhook_id, token=token
        )
        payload: dict[str, Any] = {}
        if content is not None:
            payload["content"] = content
        if embeds is not None:
            payload["embeds"] = embeds
        if username is not None:
            payload["username"] = username
        if avatar_url is not None:
            payload["avatar_url"] = avatar_url
        mentions = _resolve_allowed_mentions(
            UNSET if allowed_mentions is None else allowed_mentions,
            self._default_allowed_mentions(),
        )
        if not isinstance(mentions, UnsetType):
            payload["allowed_mentions"] = mentions
        if message_reference is not None:
            payload["message_reference"] = _payload_value(message_reference)
        if flags is not None:
            payload["flags"] = flags
        if nonce is not None:
            payload["nonce"] = nonce
        if favorite_meme_id is not None:
            payload["favorite_meme_id"] = str(favorite_meme_id)
        if sticker_ids is not None:
            payload["sticker_ids"] = [str(sticker_id) for sticker_id in sticker_ids]
        if tts is not None:
            payload["tts"] = tts
        if thread_name is not None:
            payload["thread_name"] = thread_name
        if applied_tags is not None:
            payload["applied_tags"] = [str(tag) for tag in applied_tags]
        params: dict[str, Any] = {}
        if wait:
            params["wait"] = "true"
        if thread_id is not None:
            params["thread_id"] = str(thread_id)
        if files:
            return await self.request(
                route, data=_multipart(payload, files), params=params or None
            )
        return await self.request(route, json=payload, params=params or None)

    async def get_webhook_message(
        self,
        webhook_id: int | str,
        token: str,
        message_id: int | str,
        *,
        thread_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Get a message the webhook sent.

        Calls `GET /webhooks/{webhook_id}/{token}/messages/{message_id}`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            message_id: The message ID.
            thread_id: The thread the message is in, when it isn't in the webhook's
                channel.

        Returns:
            The raw message payload.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "GET",
                "/webhooks/{webhook_id}/{token}/messages/{message_id}",
                webhook_id=webhook_id,
                token=token,
                message_id=message_id,
            ),
            params=_thread_params(thread_id),
        )

    async def edit_webhook_message(
        self,
        webhook_id: int | str,
        token: str,
        message_id: int | str,
        *,
        content: str | None | UnsetType = UNSET,
        embeds: list[dict[str, Any]] | None = None,
        allowed_mentions: Any | None | UnsetType = UNSET,
        flags: int | None = None,
        thread_id: int | str | None = None,
    ) -> dict[str, Any]:
        """Edit a message the webhook sent.

        Calls `PATCH /webhooks/{webhook_id}/{token}/messages/{message_id}`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            message_id: The message ID.
            content: The new message text. Leave it out to keep the text, or pass `None`
                to clear it.
            embeds: The new embeds. An empty list removes all embeds.
            allowed_mentions: The mention policy. The client default only applies when
                `content` changes.
            flags: The message flags bitfield.
            thread_id: The thread the message is in, when it isn't in the webhook's
                channel.

        Returns:
            The raw updated message payload.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        route = self._route(
            "PATCH",
            "/webhooks/{webhook_id}/{token}/messages/{message_id}",
            webhook_id=webhook_id,
            token=token,
            message_id=message_id,
        )
        payload: dict[str, Any] = {}
        if not isinstance(content, UnsetType):
            payload["content"] = content
        if embeds is not None:
            payload["embeds"] = embeds
        mentions = self._edit_allowed_mentions(allowed_mentions, content)
        if not isinstance(mentions, UnsetType):
            payload["allowed_mentions"] = mentions
        if flags is not None:
            payload["flags"] = flags
        return await self.request(route, json=payload, params=_thread_params(thread_id))

    async def delete_webhook_message(
        self,
        webhook_id: int | str,
        token: str,
        message_id: int | str,
        *,
        thread_id: int | str | None = None,
    ) -> None:
        """Delete a message the webhook sent.

        Calls `DELETE /webhooks/{webhook_id}/{token}/messages/{message_id}`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            message_id: The message ID.
            thread_id: The thread the message is in, when it isn't in the webhook's
                channel.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/webhooks/{webhook_id}/{token}/messages/{message_id}",
                webhook_id=webhook_id,
                token=token,
                message_id=message_id,
            ),
            params=_thread_params(thread_id),
        )

    async def execute_github_webhook(
        self,
        webhook_id: int | str,
        token: str,
        payload: dict[str, Any],
        *,
        event: str | None = None,
        delivery: str | None = None,
        thread_id: int | str | None = None,
    ) -> None:
        """Send a GitHub event through a webhook.

        Calls `POST /webhooks/{webhook_id}/{token}/github`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            payload: The GitHub event body.
            event: The GitHub event name, sent as `X-GitHub-Event`.
            delivery: The GitHub delivery ID, sent as `X-GitHub-Delivery`.
            thread_id: The thread to post in. Required for forum or media webhooks.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "POST",
                "/webhooks/{webhook_id}/{token}/github",
                webhook_id=webhook_id,
                token=token,
            ),
            json=payload,
            params=_thread_params(thread_id),
            headers={
                k: v
                for k, v in {
                    "X-GitHub-Event": event,
                    "X-GitHub-Delivery": delivery,
                }.items()
                if v is not None
            },
        )

    async def execute_instatus_webhook(
        self, webhook_id: int | str, token: str, payload: dict[str, Any]
    ) -> None:
        """Send an Instatus event through a webhook.

        Calls `POST /webhooks/{webhook_id}/{token}/instatus`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            payload: The Instatus event body.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "POST",
                "/webhooks/{webhook_id}/{token}/instatus",
                webhook_id=webhook_id,
                token=token,
            ),
            json=payload,
        )

    async def execute_slack_webhook(
        self,
        webhook_id: int | str,
        token: str,
        payload: dict[str, Any],
        *,
        thread_id: int | str | None = None,
    ) -> str:
        """Send a Slack-format message through a webhook.

        Calls `POST /webhooks/{webhook_id}/{token}/slack`.

        Args:
            webhook_id: The webhook ID.
            token: The webhook token. Keep it secret.
            payload: The Slack message body, such as `text` and `username`.
            thread_id: The thread to post in. Required for forum or media webhooks.

        Returns:
            The plain-text response body.

        Raises:
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route(
                "POST",
                "/webhooks/{webhook_id}/{token}/slack",
                webhook_id=webhook_id,
                token=token,
            ),
            json=payload,
            params=_thread_params(thread_id),
        )

    def _emoji_to_url_format(self, emoji: Any) -> str:
        if getattr(emoji, "id", None) is not None:
            return f"{emoji.name}:{emoji.id}"
        value = (
            getattr(emoji, "unicode", None)
            or getattr(emoji, "name", None)
            or str(emoji)
        )
        match = re.fullmatch("<a?:([^:]+):(\\d+)>", value)
        if match:
            return f"{match[1]}:{match[2]}"
        return emoji_lib.emojize(value, language="alias")

    async def add_reaction(
        self, channel_id: int | str, message_id: int | str, emoji: Any
    ) -> None:
        """React to a message as the current account.

        Calls `PUT /channels/{channel_id}/messages/{message_id}/reactions/{emoji}/@me`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.
            emoji: The emoji: an `Emoji` or `PartialEmoji`, custom emoji markup such as
                `<:name:123>`, or a Unicode emoji or `:alias:` string.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        emoji_str = self._emoji_to_url_format(emoji)
        await self.request(
            self._route(
                "PUT",
                "/channels/{channel_id}/messages/{message_id}/reactions/{emoji}/@me",
                channel_id=channel_id,
                message_id=message_id,
                emoji=emoji_str,
            )
        )

    async def delete_reaction(
        self,
        channel_id: int | str,
        message_id: int | str,
        emoji: Any,
        user_id: int | str = "@me",
    ) -> None:
        """Remove a reaction from a message.

        Calls `DELETE
        /channels/{channel_id}/messages/{message_id}/reactions/{emoji}/{user_id}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.
            emoji: The emoji: an `Emoji` or `PartialEmoji`, custom emoji markup such as
                `<:name:123>`, or a Unicode emoji or `:alias:` string.
            user_id: Whose reaction to remove. Defaults to `@me`, the current account.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        emoji_str = self._emoji_to_url_format(emoji)
        await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/messages/{message_id}/reactions/{emoji}/{user_id}",
                channel_id=channel_id,
                message_id=message_id,
                emoji=emoji_str,
                user_id=user_id,
            )
        )

    async def get_reaction_users(
        self,
        channel_id: int | str,
        message_id: int | str,
        emoji: Any,
        *,
        limit: int = 25,
        after: int | str | None = None,
    ) -> list[dict[str, Any]]:
        """Get one page of the users who reacted with an emoji.

        Calls `GET /channels/{channel_id}/messages/{message_id}/reactions/{emoji}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.
            emoji: The emoji: an `Emoji` or `PartialEmoji`, custom emoji markup such as
                `<:name:123>`, or a Unicode emoji or `:alias:` string.
            limit: The number of users, 1 to 100.
            after: Only return users with a higher ID.

        Returns:
            A list of raw user payloads.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        emoji_str = self._emoji_to_url_format(emoji)
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        return await self.request(
            self._route(
                "GET",
                "/channels/{channel_id}/messages/{message_id}/reactions/{emoji}",
                channel_id=channel_id,
                message_id=message_id,
                emoji=emoji_str,
            ),
            params=params,
        )

    async def delete_all_reactions(
        self, channel_id: int | str, message_id: int | str
    ) -> None:
        """Remove every reaction from a message.

        Calls `DELETE /channels/{channel_id}/messages/{message_id}/reactions`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/messages/{message_id}/reactions",
                channel_id=channel_id,
                message_id=message_id,
            )
        )

    async def delete_all_reactions_for_emoji(
        self, channel_id: int | str, message_id: int | str, emoji: Any
    ) -> None:
        """Remove every reaction of one emoji from a message.

        Calls `DELETE /channels/{channel_id}/messages/{message_id}/reactions/{emoji}`.

        Args:
            channel_id: The channel ID.
            message_id: The message ID.
            emoji: The emoji: an `Emoji` or `PartialEmoji`, custom emoji markup such as
                `<:name:123>`, or a Unicode emoji or `:alias:` string.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        emoji_str = self._emoji_to_url_format(emoji)
        await self.request(
            self._route(
                "DELETE",
                "/channels/{channel_id}/messages/{message_id}/reactions/{emoji}",
                channel_id=channel_id,
                message_id=message_id,
                emoji=emoji_str,
            )
        )

    async def get_invite(self, invite_code: str) -> dict[str, Any]:
        """Fetch an invite without using it up.

        Calls `GET /invites/{invite_code}`. Codes from created invites are
        case-sensitive; custom invite URL codes are not.

        Args:
            invite_code: The invite code (1 to 256 characters).

        Returns:
            The raw invite payload.

        Raises:
            NotFound: The invite, or the guild or channel it points to, is gone.
            HTTPException: The request failed.
        """
        return await self.request(
            self._route("GET", "/invites/{invite_code}", invite_code=invite_code)
        )

    async def delete_invite(self, invite_code: str) -> None:
        """Delete an invite.

        Calls `DELETE /invites/{invite_code}`.

        Args:
            invite_code: The invite code.

        Raises:
            Forbidden: You lack the permission this route needs.
            NotFound: A resource named in the route doesn't exist.
            HTTPException: The request failed.
        """
        await self.request(
            self._route("DELETE", "/invites/{invite_code}", invite_code=invite_code)
        )
