"""The `Client` class: the connection to Fluxer, its caches and its event system.

For a bot with prefix commands, use `fluxer.ext.commands.Bot`, which builds on it.
"""

from __future__ import annotations

from ._model_factory import _snapshot

import asyncio
import logging
import warnings
import uuid
from collections.abc import Awaitable, Iterable
from typing import TYPE_CHECKING, Any, Callable, Coroutine

if TYPE_CHECKING:
    from .activity import BaseActivity
    from .voice import VoiceClient

from .enums import Intents
from ._logging import _LIBRARY_LOGGER, _logging_configured, setup_logging
from ._types import UNSET, UnsetType
from .errors import GatewayNotConnected
from .fluxer_models import (
    SearchAuthorType,
    SearchContentType,
    SearchEmbedType,
    SearchResponse,
    SearchSortBy,
    SearchSortOrder,
    parse_search_response,
)
from .gateway import Gateway
from .http import HTTPClient
from .invite import Invite
from .mentions import AllowedMentions
from .models import Channel, Guild, Message, User, UserProfile, VoiceState, Webhook
from .models.member import GuildMember
from .state import ConnectionState

log = logging.getLogger(__name__)

# Type alias for event handlers
EventHandler = Callable[..., Coroutine[Any, Any, None]]


def _validate_shard_count(shard_count: int | None) -> None:
    """Check a shard count against Fluxer's documented 1 to 16,384 range."""
    if shard_count is not None and not 1 <= shard_count <= 16384:
        raise ValueError("shard_count must be from 1 to 16384")


_MAX_IGNORED_EVENTS = 256
# The session needs these to start and resume, so they can never be ignored.
_REQUIRED_EVENTS = frozenset({"READY", "RESUMED"})


def _normalize_ignored_events(events: Iterable[str] | None) -> tuple[str, ...]:
    """Validate an `ignored_events` value and return it upper-cased, without duplicates."""
    if events is None:
        return ()
    if isinstance(events, str):
        raise TypeError("ignored_events must be an iterable of event names, not a str")
    names: dict[str, None] = {}
    for event in events:
        if not isinstance(event, str):
            raise TypeError(
                f"ignored_events entries must be str, not {type(event).__name__}"
            )
        name = event.strip().upper()
        if not name or not all(c.isalnum() or c == "_" for c in name):
            raise ValueError(f"{event!r} is not a Dispatch event name")
        if name in _REQUIRED_EVENTS:
            raise ValueError(f"{name} can't be ignored; the session needs it")
        names[name] = None
    if len(names) > _MAX_IGNORED_EVENTS:
        raise ValueError(
            f"ignored_events can list at most {_MAX_IGNORED_EVENTS} events"
        )
    return tuple(names)


def _invite_code(value: str) -> str:
    """Return the invite code from a bare code or an invite link.

    A link's code is its last path segment; a query string or fragment is ignored.
    """
    value = value.strip()
    if "/" not in value:
        return value
    path = value.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    return path.rsplit("/", 1)[-1]


class Client:
    """A connection to Fluxer that keeps a cache and dispatches events.

    It opens one Gateway session, keeps guilds, channels, members, messages and
    voice states cached from Gateway events, and calls your `on_*` handlers.
    Start it with `run()` (blocking) or `await start()`. For a bot with prefix
    commands, use `fluxer.ext.commands.Bot`, a subclass with a command framework.

    Attributes:
        intents: The deprecated `intents` value passed in, or `Intents.default()`.
            It is kept for compatibility only; Fluxer has no intents and
            receives every event.
        api_url: The versioned REST base URL, such as `https://api.example.com/v1`.
            It is the `api_url` you passed (or `None`) until `start()` runs
            instance discovery and fills in the discovered URL.
        instance_url: The instance origin used for discovery, or `None` to use
            the official instance (unless `api_url` was given).
        shard_id: The shard this client runs, or `None` when it isn't sharded.
        shard_count: The total number of shards, or `None` when it isn't sharded.
        ignored_events: The Dispatch event names Fluxer doesn't send to this
            client, upper-cased and without duplicates. Empty when nothing is
            ignored.
    """

    def __init__(
        self,
        *,
        intents: Intents | None = None,
        api_url: str | None = None,
        instance_url: str | None = None,
        max_retries: int = 5,
        retry_forever: bool = False,
        max_messages: int = 1000,
        cache_members: bool = True,
        max_private_channels: int | None | UnsetType = UNSET,
        enable_debug_events: bool = False,
        allowed_mentions: AllowedMentions | None = None,
        shard_id: int | None = None,
        shard_count: int | None = None,
        ignored_events: Iterable[str] | None = None,
    ) -> None:
        """Create a client. Every argument is keyword-only and optional.

        Args:
            intents: Deprecated; passing it emits a `DeprecationWarning`. Fluxer
                has no Gateway intents, so this filters nothing. Defaults to
                `None`.
            api_url: A versioned REST base URL to use instead of the one from
                instance discovery, such as `https://api.example.com/v1`
                (include any path prefix). Must be an absolute `http`/`https`
                URL without credentials, query or fragment. Defaults to `None`.
            instance_url: The origin of the Fluxer instance to connect to, such
                as `https://chat.example.com`. The client reads
                `/.well-known/fluxer` there to find the API and Gateway URLs.
                Defaults to `None`, which means the official instance
                (`https://fluxer.com`) unless `api_url` is given.
            max_retries: How many times a failed HTTP request is retried after
                the first attempt, for rate limits (429), server errors (5xx) and
                connection errors. `0` disables retries. Defaults to `5`.
            retry_forever: Whether requests that can be safely resent keep
                retrying with no limit, ignoring `max_retries`. Defaults to
                `False`.
            max_messages: How many messages the message cache keeps; the oldest
                are dropped first. `0` or less disables the cache, so
                `get_message()` and edit/delete events for old messages see
                nothing cached. Defaults to `1000`.
            cache_members: Whether guilds keep members in the cache between
                events. With `False`, members are still built for the events
                that carry them, but `Guild.members` stays mostly empty.
                Defaults to `True`.
            max_private_channels: How many DM and group DM channels to keep
                cached; the least recently used are dropped first. `None` means
                no limit. When omitted, the limit is 128 for bots and none for
                user accounts.
            enable_debug_events: Whether to dispatch the debug events
                `on_socket_raw_receive`, `on_socket_raw_send` and
                `on_socket_event_type`. Defaults to `False`.
            allowed_mentions: The default mention policy for every message this
                client sends. A per-message `allowed_mentions` is merged over
                it. Defaults to `None` (Fluxer's defaults).
            shard_id: The shard this client runs, from `0` to
                `shard_count - 1`. It receives only the guilds that shard owns.
                Pass it together with `shard_count`. To run several shards in
                one process, use `AutoShardedClient` instead.
            shard_count: The total number of shards across all processes, from
                1 to 16,384. Pass it together with `shard_id`.
            ignored_events: Gateway Dispatch event names that Fluxer should not
                send to this client, such as `["TYPING_START",
                "PRESENCE_UPDATE"]`. This is Fluxer's replacement for intents:
                the events are dropped on the server, so their handlers never
                run and the cache doesn't see them. Names are case-insensitive;
                at most 256. Fluxer still sends `MESSAGE_CREATE` for messages
                that mention the bot directly or use `@here`/`@everyone`.
                Defaults to `None` (receive everything).

        Raises:
            TypeError: `ignored_events` is a `str` or has an entry that isn't one.
            ValueError: Only one of `shard_id` and `shard_count` was given, they
                are out of range, `max_private_channels` is negative, or
                `ignored_events` has an invalid name, `READY` or `RESUMED`, or
                more than 256 events.
        """
        if intents is not None:
            warnings.warn(
                "Intents are a deprecated compatibility option; Fluxer does not filter Gateway events by intents",
                DeprecationWarning,
                stacklevel=2,
            )
        self.intents: Intents = intents if intents is not None else Intents.default()
        self.api_url: str | None = api_url
        self.instance_url: str | None = instance_url
        self._http: HTTPClient | None = None
        self._gateway: Gateway | None = None
        self._event_handlers: dict[str, list[EventHandler]] = {}
        self._handler_tasks: set[asyncio.Task[None]] = set()
        self._state = ConnectionState(
            max_messages=max_messages,
            cache_members=cache_members,
            max_private_channels=max_private_channels,
        )
        self._guilds = self._state.guilds
        self._channels = self._state.channels
        self._voice_states = self._state.voice_states
        self._users = self._state.users
        self._voice_tombstones = self._state._voice_tombstones
        self._pending_voice: dict[int, VoiceClient] = {}
        self._active_voice: dict[int, VoiceClient] = {}
        self._voice_mutations: dict[str, VoiceClient] = {}
        self._closed: bool = False
        self._ready = asyncio.Event()
        self._waiters: dict[
            str, list[tuple[asyncio.Future[Any], Callable[..., bool] | None]]
        ] = {}
        self._max_retries = max_retries
        self._retry_forever = retry_forever
        self._enable_debug_events = enable_debug_events
        self.allowed_mentions = allowed_mentions
        self._token: str | None = None
        if (shard_id is None) != (shard_count is None):
            raise ValueError("shard_id and shard_count must be passed together")
        _validate_shard_count(shard_count)
        if shard_id is not None and shard_count is not None:
            if not 0 <= shard_id < shard_count:
                raise ValueError("shard_id must be from 0 to shard_count - 1")
        self.shard_id: int | None = shard_id
        self.shard_count: int | None = shard_count
        self._state.shard_count = shard_count
        self.ignored_events: tuple[str, ...] = _normalize_ignored_events(ignored_events)

    @property
    def _user(self) -> User | None:
        return self._state.user

    @_user.setter
    def _user(self, value: User | None) -> None:
        self._state.user = value

    @property
    def user(self) -> User | None:
        """The user this client is logged in as.

        `None` until READY has been received.
        """
        return self._user

    @property
    def allowed_mentions(self) -> AllowedMentions | None:
        """The default mention policy for every message this client sends.

        `None` means Fluxer's defaults. Assign a new `AllowedMentions` to change it.
        """
        return self._state.allowed_mentions

    @allowed_mentions.setter
    def allowed_mentions(self, value: AllowedMentions | None) -> None:
        """Set the default mention policy.

        Args:
            value: The policy, or `None` to use Fluxer's defaults.

        Raises:
            TypeError: `value` is not an `AllowedMentions` or `None`.
        """
        if value is not None and not isinstance(value, AllowedMentions):
            raise TypeError(
                f"allowed_mentions must be AllowedMentions, not {type(value).__name__}"
            )
        self._state.allowed_mentions = value

    @property
    def latency(self) -> float:
        """The Gateway latency: seconds between a heartbeat and its acknowledgement.

        Multiply by 1000 for milliseconds, e.g. ``round(bot.latency * 1000)``.
        It is ``float("inf")`` while connected but before the first
        acknowledgement, and ``float("nan")`` before any connection has started.
        """
        return float("nan") if self._gateway is None else self._gateway.latency

    @property
    def guilds(self) -> list[Guild]:
        """The cached guilds the client is in.

        Filled from READY and Guild Create events, so it is empty before then.
        """
        return list(self._guilds.values())

    def is_ready(self) -> bool:
        """Return whether READY has been received on the current connection.

        It becomes `False` again when the client closes or starts over.
        """
        return self._ready.is_set()

    def is_closed(self) -> bool:
        """Return whether the client has been closed.

        `True` once `close()` has run, until the next `start()`.
        """
        return self._closed

    @property
    def loop(self) -> asyncio.AbstractEventLoop:
        """The asyncio event loop the client runs on.

        This is the running loop when there is one.
        """
        try:
            return asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.get_event_loop()

    async def wait_until_ready(self) -> None:
        """Wait until the client has received READY from the Gateway.

        Useful in background tasks that need the cache filled first.
        """
        await self._ready.wait()

    async def wait_for(
        self,
        event: str,
        *,
        check: Callable[..., bool] | None = None,
        timeout: float | None = None,
    ) -> Any:
        """Wait for the next dispatch of an event that passes `check`.

        Works with every event the client fires, including custom ones sent
        with `dispatch()`. The Events guide lists the event names and their
        arguments.

        Example:
            ```python
            def check(m):
                return m.author.id == ctx.author.id and m.channel_id == ctx.channel.id

            msg = await client.wait_for("message", check=check, timeout=30)
            ```

        Args:
            event: The event name, with or without the `on_` prefix, such as
                `"message"` or `"reaction_add"`.
            check: A regular (non-async) function called with the event's
                arguments; return `True` to accept the event. `None` accepts the
                first one.
            timeout: The most seconds to wait. `None` waits forever.

        Returns:
            The event's single argument, or a tuple of its arguments when it
            has several (for example `(reaction, user)`).

        Raises:
            asyncio.TimeoutError: `timeout` passed without a matching event.
            Exception: Whatever `check` raises is raised here.
        """
        event_name = event[3:] if event.startswith("on_") else event
        future: asyncio.Future[Any] = self.loop.create_future()
        waiter = (future, check)
        self._waiters.setdefault(event_name, []).append(waiter)
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            waiters = self._waiters.get(event_name)
            if waiters and waiter in waiters:
                waiters.remove(waiter)
            if waiters == []:
                self._waiters.pop(event_name, None)

    def get_guild(self, id: int | str) -> Guild | None:
        """Return a guild from the cache.

        Args:
            id: The guild ID.

        Returns:
            The guild, or `None` if it isn't cached or `id` isn't a valid ID.
        """
        try:
            return self._guilds.get(int(id))
        except (TypeError, ValueError):
            return None

    def get_channel(self, id: int | str) -> Channel | None:
        """Return a channel or thread from the cache.

        Args:
            id: The channel ID.

        Returns:
            The channel, or `None` if it isn't cached or `id` isn't a valid ID.
        """
        try:
            return self._state.get_channel(int(id))
        except (TypeError, ValueError):
            return None

    def get_member(
        self, guild_id: int | str | None, user_id: int | str
    ) -> GuildMember | None:
        """Return a guild member from the cache.

        Args:
            guild_id: The guild ID. `None` returns `None`.
            user_id: The member's user ID.

        Returns:
            The member, or `None` if it isn't cached or an ID isn't valid.
        """
        try:
            guild_key = int(guild_id) if guild_id is not None else None
            user_key = int(user_id)
        except (TypeError, ValueError):
            return None
        return self._state.get_member(guild_key, user_key)

    def get_message(self, message_id: int | str | None) -> Message | None:
        """Return a message from the message cache.

        Args:
            message_id: The message ID.

        Returns:
            The message, or `None` if it isn't cached.
        """
        return self._state.get_message(message_id)

    @property
    def cached_messages(self) -> list[Message]:
        """The messages in the message cache, oldest first.

        Its size is capped by the `max_messages` constructor argument.
        """
        return list(self._state.messages.values())

    # =========================================================================
    # Event registration
    # =========================================================================

    def event(self, func: EventHandler) -> EventHandler:
        """Register a coroutine as an event handler, named after the event.

        The function name picks the event:

        ```python
        @client.event
        async def on_message(message):
            ...
        ```

        Events use the equivalent names and arguments wherever Fluxer has the
        same concept, for example `on_message(message)`,
        `on_message_edit(before, after)`, `on_reaction_remove(reaction, user)`
        and `on_member_join(member)`. Every Gateway dispatch is also delivered
        as `on_<lowercase_name>_data(payload)`. The Events guide has the full
        list. Unlike the equivalent, registering a second handler with the same
        name adds it instead of replacing the first.

        Args:
            func: The coroutine function to register. Its name must start
                with `on_`.

        Returns:
            `func` unchanged, so the decorator can be stacked.

        Raises:
            ValueError: The function name doesn't start with `on_`.
        """
        event_name = func.__name__
        if not event_name.startswith("on_"):
            raise ValueError(f"Event handler must start with 'on_', got '{event_name}'")

        self.add_listener(func)
        return func

    def on(self, event_name: str) -> Callable[[EventHandler], EventHandler]:
        """Return a decorator that registers a handler for a named event.

        ```python
        @client.on("message")
        async def handle_msg(message):
            ...
        ```

        Args:
            event_name: The event name without the `on_` prefix, such as
                `"message"`.

        Returns:
            A decorator that registers the function and returns it unchanged.
        """

        def decorator(func: EventHandler) -> EventHandler:
            self.add_listener(func, f"on_{event_name}")
            return func

        return decorator

    def add_listener(self, func: EventHandler, name: str | None = None) -> None:
        """Register a coroutine function as a handler for an event.

        A function can be registered for several events, and an event can have
        any number of handlers.

        Args:
            func: The coroutine function to call when the event fires.
            name: The event to listen to, with the `on_` prefix, such as
                `"on_message"`. Defaults to the function's name.
        """
        self._event_handlers.setdefault(name or func.__name__, []).append(func)

    def remove_listener(self, func: EventHandler, name: str | None = None) -> None:
        """Remove a handler registered with `add_listener()`, `listen()` or `event`.

        Does nothing if the handler isn't registered for that event.

        Args:
            func: The handler to remove.
            name: The event it was registered for, with the `on_` prefix.
                Defaults to the function's name.
        """
        handlers = self._event_handlers.get(name or func.__name__)
        if handlers and func in handlers:
            handlers.remove(func)

    def listen(self, name: str | None = None) -> Callable[[EventHandler], EventHandler]:
        """Return a decorator that registers a function as an extra event handler.

        Unlike `event`, the function can have any name and several listeners can
        share an event:

        ```python
        @client.listen("on_message")
        async def log_message(message):
            ...
        ```

        Args:
            name: The event to listen to, with the `on_` prefix. Defaults to the
                function's name.

        Returns:
            A decorator that registers the function and returns it unchanged.
        """

        def decorator(func: EventHandler) -> EventHandler:
            self.add_listener(func, name)
            return func

        return decorator

    def dispatch(self, event_name: str, *args: Any, **kwargs: Any) -> None:
        """Fire an event by hand, such as a custom event of your own.

        Every handler registered for `event_name` is scheduled as a task, and
        pending `wait_for()` calls for it are resolved when no keyword
        arguments are passed.

        Args:
            event_name: The event to fire, with the `on_` prefix, such as
                `"on_my_event"`.
            *args: Positional arguments passed to each handler.
            **kwargs: Keyword arguments passed to each handler.
        """
        log.debug("Dispatching event %s", event_name)
        if not kwargs:
            self._dispatch_waiters(event_name, *args)
        for handler in tuple(self._event_handlers.get(event_name, ())):
            self.loop_create_task(
                self._run_event_handler(event_name, handler, *args, **kwargs)
            )

    def loop_create_task(self, coro: Awaitable[Any]) -> None:
        """Schedule an awaitable to run in the background on the event loop.

        Args:
            coro: The coroutine or awaitable to run. Its result is discarded.
        """
        asyncio.ensure_future(coro)

    async def _run_event_handler(
        self, event_name: str, handler: EventHandler, *args: Any, **kwargs: Any
    ) -> None:
        """Run one handler and report its errors without stopping dispatch."""
        try:
            await handler(*args, **kwargs)
        except Exception:
            try:
                await self.on_error(event_name, *args, **kwargs)
            except Exception:
                log.exception("Error in on_error while handling '%s'", event_name)

    async def on_error(self, event_method: str, /, *args: Any, **kwargs: Any) -> None:
        """Handle an exception raised by an event handler.

        Called from inside the ``except`` block, so ``sys.exc_info()`` and
        ``traceback.format_exc()`` describe the error. Handlers registered as
        ``on_error`` (through ``@client.event`` or ``listen``) receive the event
        name and the event's arguments; without any, the error is logged.
        Override this method in a subclass to replace the default.

        Args:
            event_method: The event whose handler failed, such as `on_message`.
            *args: The positional arguments the failing handler received.
            **kwargs: The keyword arguments the failing handler received.
        """
        handlers = tuple(self._event_handlers.get("on_error", ()))
        if not handlers or event_method == "on_error":
            log.exception("Error in event handler '%s'", event_method)
            return
        for handler in handlers:
            try:
                await handler(event_method, *args, **kwargs)
            except Exception:
                log.exception("Error in on_error handler for '%s'", event_method)

    # =========================================================================
    # Event dispatching
    # =========================================================================

    async def _dispatch(self, event_name: str, data: Any) -> None:
        """Called by the Gateway when a dispatch event is received.

        This method:
        1. Parses the raw data into model objects
        2. Updates internal caches
        3. Fires matching user event handlers
        4. Fires ``on_<gateway_event_name>_data`` with the original payload
        """
        log.debug("Dispatching gateway event %s", event_name)
        try:
            await self._dispatch_modeled(event_name, data)
        finally:
            await self._fire(f"on_{event_name.lower()}_data", data)

    async def _dispatch_modeled(self, event_name: str, data: Any) -> None:
        """Apply state updates before delivering public callbacks."""
        self._state.http = self._http
        if self._http is not None:
            self._http._state = self._state
        if event_name in ("VOICE_SERVER_UPDATE", "VOICE_STATE_ACK"):
            await self._dispatch_voice_control(event_name, data)
            return
        events = self._session_events(
            event_name, self._state._parse_dispatch(event_name, data)
        )
        for name, args in events:
            await self._fire(name, *args)
            if name == "on_message":
                self._on_gateway_message(args[0])

    def _session_events(
        self, event_name: str, events: list[tuple[str, tuple[Any, ...]]]
    ) -> list[tuple[str, tuple[Any, ...]]]:
        """Track readiness and adjust session events before they fire."""
        if event_name == "READY":
            self._ready.set()
        return events

    def _on_gateway_message(self, message: Message) -> None:
        """Allow command clients to consume the already parsed message."""

    async def _dispatch_voice_control(self, event_name: str, data: Any) -> None:
        """Deliver voice transport control outside the entity cache."""
        match event_name:
            case "VOICE_SERVER_UPDATE":
                if data.get("guild_id") is None:
                    return
                guild_id = int(data["guild_id"])
                vc = self._pending_voice.get(guild_id) or self._active_voice.get(
                    guild_id
                )
                if vc is not None and int(data["channel_id"]) == vc.channel_id:
                    if data.get("connection_id") is not None:
                        vc._connection_id = data["connection_id"]
                    if data.get("e2ee_key") is not None:
                        vc._reject_placement(
                            "This voice integration cannot consume an encrypted grant"
                        )
                    elif data.get("connection_id") is not None:
                        await vc._on_voice_server_update(
                            data["endpoint"], data["token"], data["connection_id"]
                        )

            case "VOICE_STATE_ACK":
                vc = self._voice_mutations.get(data.get("mutation_id", ""))
                if vc is not None and data.get("error_code"):
                    vc._reject_placement(
                        f"Voice placement rejected: {data['error_code']}"
                    )
                await self._fire("on_voice_state_ack", data)

    def _replace_guild_snapshot(self, data: dict[str, Any]) -> Guild:
        """Delegate a live guild snapshot to the state owner."""
        return self._state._guild_snapshot(data)

    def _store_member(self, data: dict[str, Any], guild_id: int) -> GuildMember:
        """Delegate live membership hydration to the state owner."""
        return self._state._member(data, guild_id)

    def _parse_message(self, data: dict[str, Any]) -> Message:
        """Parse a live message through the state owner."""
        return self._state.store_message(Message.from_data(data, self._http))

    async def _fire(self, event_name: str, *args: Any) -> None:
        """Fire all registered handlers for an event."""
        self._dispatch_waiters(event_name, *args)

        for handler in tuple(self._event_handlers.get(event_name, ())):
            task = asyncio.create_task(
                self._run_event_handler(event_name, handler, *args)
            )
            self._handler_tasks.add(task)
            task.add_done_callback(self._handler_tasks.discard)
        # Start callbacks without letting a callback awaiting another event block receiving it.
        await asyncio.sleep(0)

    def _dispatch_waiters(self, event_name: str, *args: Any) -> None:
        waiter_name = event_name[3:] if event_name.startswith("on_") else event_name
        waiters = self._waiters.get(waiter_name)
        if not waiters:
            return

        result = args[0] if len(args) == 1 else args
        remaining = []
        for future, check in waiters:
            if future.cancelled() or future.done():
                continue
            try:
                passed = check is None or check(*args)
            except Exception as exc:
                future.set_exception(exc)
                continue
            if passed:
                future.set_result(result)
            else:
                remaining.append((future, check))

        if remaining:
            self._waiters[waiter_name] = remaining
        else:
            self._waiters.pop(waiter_name, None)

    # =========================================================================
    # HTTP convenience methods
    # =========================================================================

    async def fetch_channel(self, channel_id: str) -> Channel:
        """Fetch a channel or thread from the API, skipping the cache.

        Args:
            channel_id: The channel ID.

        Returns:
            The channel.

        Raises:
            Forbidden: You can't view the channel.
            NotFound: The channel doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_channel(channel_id)
        channel = _snapshot(Channel.from_data, data, self._http)
        channel._state = self._state
        return channel

    async def fetch_message(self, channel_id: str, message_id: str) -> Message:
        """Fetch one message from the API.

        Args:
            channel_id: The ID of the channel the message is in.
            message_id: The message ID.

        Returns:
            The message.

        Raises:
            Forbidden: You can't read the channel's message history.
            NotFound: The channel or message doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_message(channel_id, message_id)
        message = _snapshot(Message.from_data, data, self._http)
        message._state = self._state
        return message

    async def search_messages(
        self,
        *,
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
    ) -> SearchResponse:
        """Search indexed messages in one guild or channel.

        Every filter is optional, but you must give `context_guild_id` or
        `context_channel_id`. When both are given, Fluxer searches the guild.
        A guild search only covers channels where you have `VIEW_CHANNEL` and
        `READ_MESSAGE_HISTORY`. List filters marked "all" need every value to
        match; the others match any value.

        Args:
            context_channel_id: The channel to search.
            context_guild_id: The guild to search.
            channel_ids: Narrow a guild search to these channels (at most 500).
                Ignored in a channel search.
            channel_id: An alias of `channel_ids` that Fluxer also accepts.
            hits_per_page: Messages per page, 1 to 25. Fluxer's default is 25.
            page: The page number, 1 to 400. Fluxer's default is 1.
            cursor: Not used for paging by Fluxer; leave it out.
            min_id: Only match messages with an ID greater than this.
            max_id: Only match messages with an ID less than this.
            content: The text query (1 to 1,024 characters). A message must
                contain every word of it.
            contents: Alternative text queries (at most 100).
            exact_phrases: Phrases that must all appear, words adjacent and in
                order (at most 10).
            exclude_channel_id: Channels to leave out (at most 500).
            author_id: Only match messages by these users (any of them).
            exclude_author_id: Leave out messages by these users.
            author_type: Only match these author types: `"user"`, `"bot"` or
                `"webhook"` (any of them).
            exclude_author_type: Leave out these author types.
            mentions: User IDs that must all be mentioned.
            exclude_mentions: Leave out messages mentioning any of these users.
            mention_everyone: Only match messages that do (`True`) or don't
                (`False`) mention everyone.
            pinned: Only match pinned (`True`) or unpinned (`False`) messages.
            has: Content types that must all be present, such as `"image"`,
                `"file"`, `"embed"`, `"link"`, `"sticker"` or `"snapshot"`.
            exclude_has: Content types that must not be present.
            embed_type: Embed types that must all be present: `"image"`,
                `"video"` or `"article"`.
            exclude_embed_type: Embed types to leave out.
            embed_provider: Embed provider names that must all be present
                (exact, case-sensitive).
            exclude_embed_provider: Embed provider names to leave out.
            link_hostname: Link hostnames that must all be present (exact,
                case-sensitive).
            exclude_link_hostname: Link hostnames to leave out.
            attachment_filename: Attachment filenames that must all be present
                (exact, case-sensitive).
            exclude_attachment_filename: Attachment filenames to leave out.
            attachment_extension: Attachment extensions that must all be
                present, lowercase without the dot, such as `"png"`.
            exclude_attachment_extension: Attachment extensions to leave out.
            sort_by: `"timestamp"` (Fluxer's default) or `"relevance"`.
            sort_order: `"desc"` for newest first (Fluxer's default) or `"asc"`.
            include_nsfw: Whether age-restricted channels can give results.
                Fluxer's default is `False`.

        Returns:
            A `SearchResult` page of matches, or a `SearchIndexing` object when
            a channel isn't indexed yet; retry the same search later in that case.

        Raises:
            ValueError: Neither `context_channel_id` nor `context_guild_id` was
                given.
            Forbidden: You can't read a channel in `channel_ids`, the instance
                has no search backend, or the channel is age-restricted.
            HTTPException: The request failed, for example a channel in
                `channel_ids` is from another guild.

        Note:
            Bots can only search one guild or channel at a time (Fluxer's
            `current` scope).
        """
        if context_channel_id is None and context_guild_id is None:
            raise ValueError("A context_channel_id or context_guild_id is required")
        assert self._http is not None
        data = await self._http.search_messages(
            scope="current",
            context_channel_id=context_channel_id,
            context_guild_id=context_guild_id,
            channel_ids=channel_ids,
            channel_id=channel_id,
            hits_per_page=hits_per_page,
            page=page,
            cursor=cursor,
            min_id=min_id,
            max_id=max_id,
            content=content,
            contents=contents,
            exact_phrases=exact_phrases,
            exclude_channel_id=exclude_channel_id,
            author_id=author_id,
            exclude_author_id=exclude_author_id,
            author_type=author_type,
            exclude_author_type=exclude_author_type,
            mentions=mentions,
            exclude_mentions=exclude_mentions,
            mention_everyone=mention_everyone,
            pinned=pinned,
            has=has,
            exclude_has=exclude_has,
            embed_type=embed_type,
            exclude_embed_type=exclude_embed_type,
            embed_provider=embed_provider,
            exclude_embed_provider=exclude_embed_provider,
            link_hostname=link_hostname,
            exclude_link_hostname=exclude_link_hostname,
            attachment_filename=attachment_filename,
            exclude_attachment_filename=exclude_attachment_filename,
            attachment_extension=attachment_extension,
            exclude_attachment_extension=exclude_attachment_extension,
            sort_by=sort_by,
            sort_order=sort_order,
            include_nsfw=include_nsfw,
        )
        return parse_search_response(data, self._http)

    async def delete_message(
        self, channel_id: int | str, message_id: int | str
    ) -> None:
        """Delete a message by ID without fetching it first.

        Deleting someone else's message needs `MANAGE_MESSAGES` in the channel.

        Example:
            ```python
            await client.delete_message(channel_id=123456, message_id=789012)
            ```

        Args:
            channel_id: The ID of the channel the message is in.
            message_id: The ID of the message to delete.

        Raises:
            Forbidden: You can't delete this message.
            NotFound: The channel or message doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        await self._http.delete_message(channel_id, message_id)

    async def fetch_guild(self, guild_id: str) -> Guild:
        """Fetch a guild from the API, skipping the cache.

        The returned guild is a snapshot from the REST API; it doesn't carry
        channels, members or other Gateway-only data.

        Args:
            guild_id: The guild ID.

        Returns:
            The guild.

        Raises:
            Forbidden: You aren't in the guild.
            NotFound: The guild doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_guild(guild_id)
        return _snapshot(Guild.from_data, data, self._http)

    async def fetch_user(self, user_id: str) -> User:
        """Fetch a user from the API, skipping the cache.

        Args:
            user_id: The user ID.

        Returns:
            The user.

        Raises:
            NotFound: The user doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_user(user_id)
        return _snapshot(User.from_data, data, self._http)

    async def fetch_invite(self, url: str) -> Invite:
        """Fetch an invite by its code or its link, without using it up.

        Args:
            url: An invite code such as `"aBc123"`, or an invite link ending in
                the code, such as `"https://fluxer.gg/aBc123"`.

        Returns:
            The invite.

        Raises:
            NotFound: The invite doesn't exist, or its guild or channel is gone.
            HTTPException: The request failed.
        """
        assert self._http is not None
        code = _invite_code(url)
        data = await self._http.get_invite(code)
        return Invite.from_data(data, self._http)

    async def refresh_attachment_urls(self, *urls: str) -> dict[str, str]:
        """Sign expiring attachment URLs again.

        Fluxer signs attachment URLs for about a day. This asks for fresh
        signatures, sending up to 50 URLs per request. A URL that isn't an
        attachment URL of this instance comes back unchanged.

        Args:
            *urls: The attachment URLs to refresh. Duplicates are sent once.

        Returns:
            A mapping of each given URL to its refreshed URL.

        Raises:
            HTTPException: The request failed.
        """
        assert self._http is not None
        unique = list(dict.fromkeys(urls))
        refreshed: dict[str, str] = {}
        for start in range(0, len(unique), 50):
            batch = unique[start : start + 50]
            data = await self._http.refresh_attachment_urls(batch)
            for original, item in zip(batch, data.get("refreshed_urls", [])):
                refreshed[original] = item.get("refreshed") or original
        return refreshed

    async def fetch_user_profile(
        self, user_id: str, *, guild_id: str | None = None
    ) -> UserProfile:
        """Fetch a user's full profile from the API.

        The profile has fields the basic user object lacks, such as the bio,
        pronouns and banner.

        Args:
            user_id: The ID of the user whose profile to fetch.
            guild_id: A guild to include the user's guild profile (nickname,
                guild avatar and so on) from. Defaults to `None`.

        Returns:
            The user and their profile.

        Raises:
            Forbidden: You aren't allowed to see this profile.
            NotFound: The user doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_user_profile(user_id, guild_id=guild_id)
        return UserProfile.from_data(
            data, self._http, guild_id=int(guild_id) if guild_id is not None else None
        )

    async def fetch_webhook(self, webhook_id: str) -> Webhook:
        """Fetch a webhook by ID.

        Needs `MANAGE_WEBHOOKS` in the webhook's channel.

        Args:
            webhook_id: The webhook ID.

        Returns:
            The webhook.

        Raises:
            Forbidden: You don't have `MANAGE_WEBHOOKS`.
            NotFound: The webhook doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_webhook(webhook_id)
        return Webhook.from_data(data, self._http)

    async def fetch_channel_webhooks(self, channel_id: str) -> list[Webhook]:
        """Fetch every webhook in a channel.

        Needs `MANAGE_WEBHOOKS` in the channel.

        Args:
            channel_id: The channel ID.

        Returns:
            The channel's webhooks.

        Raises:
            Forbidden: You don't have `MANAGE_WEBHOOKS`.
            NotFound: The channel doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_channel_webhooks(channel_id)
        return [Webhook.from_data(w, self._http) for w in data]

    async def fetch_guild_webhooks(self, guild_id: str) -> list[Webhook]:
        """Fetch every webhook in a guild.

        Only webhooks in channels where you have `VIEW_CHANNEL` and
        `MANAGE_WEBHOOKS` are returned.

        Args:
            guild_id: The guild ID.

        Returns:
            The guild's webhooks.

        Raises:
            Forbidden: You don't have `MANAGE_WEBHOOKS`.
            NotFound: The guild doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        data = await self._http.get_guild_webhooks(guild_id)
        return [Webhook.from_data(w, self._http) for w in data]

    async def create_webhook(
        self, channel_id: str, *, name: str, avatar: str | None = None
    ) -> Webhook:
        """Create a webhook in a channel.

        Needs `MANAGE_WEBHOOKS` in the channel.

        Args:
            channel_id: The ID of the channel to create the webhook in.
            name: The webhook's name (1 to 80 characters).
            avatar: The avatar image as a base64 string or data URI, or `None`
                for no avatar. Defaults to `None`.

        Returns:
            The new webhook, including its token.

        Raises:
            Forbidden: You don't have `MANAGE_WEBHOOKS`.
            NotFound: The channel doesn't exist.
            HTTPException: The request failed, for example an invalid name.
        """
        assert self._http is not None
        data = await self._http.create_webhook(channel_id, name=name, avatar=avatar)
        return Webhook.from_data(data, self._http)

    # =========================================================================
    # Voice methods
    # =========================================================================

    async def join_voice(
        self,
        guild_id: int,
        channel_id: int,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> VoiceClient:
        """Join a voice channel and wait until the voice connection is ready.

        Args:
            guild_id: The ID of the guild the channel is in.
            channel_id: The ID of the voice channel to join.
            self_mute: Whether to join self-muted. Defaults to `False`.
            self_deaf: Whether to join self-deafened. Defaults to `False`.

        Returns:
            The connected voice client.

        Raises:
            ImportError: The `voice` extra isn't installed.
            RuntimeError: The client hasn't connected yet, a voice connection
                for this guild is already pending or active, or Fluxer
                rejected the placement.
            GatewayNotConnected: The Gateway session that serves this guild
                isn't connected.

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        # Lazy import: fluxer.voice requires the optional `voice` extra (livekit)
        # and raises ImportError when it is missing.
        from .voice import VoiceClient  # noqa: PLC0415

        if self._gateway is None:
            raise RuntimeError("Cannot join voice before connecting")
        gateway = self._gateway_for(guild_id)

        if guild_id in self._pending_voice or (
            guild_id in self._active_voice and self._active_voice[guild_id].is_connected
        ):
            raise RuntimeError(
                "A voice connection is already pending or active for this guild"
            )
        vc = VoiceClient(guild_id, channel_id, gateway)
        mutation_id = uuid.uuid4().hex
        self._pending_voice[guild_id] = vc
        self._voice_mutations[mutation_id] = vc
        try:
            await gateway.update_voice_state(
                guild_id=str(guild_id),
                channel_id=str(channel_id),
                self_mute=self_mute,
                self_deaf=self_deaf,
                mutation_id=mutation_id,
            )
            await vc._wait_until_connected()
        except BaseException:
            await vc.disconnect()
            raise
        else:
            self._active_voice[guild_id] = vc
            return vc
        finally:
            self._pending_voice.pop(guild_id, None)
            self._voice_mutations.pop(mutation_id, None)

    def get_voice_state(self, guild_id: int, user_id: int) -> VoiceState | None:
        """Return a user's cached voice state in a guild.

        Args:
            guild_id: The guild ID.
            user_id: The user ID.

        Returns:
            The voice state, or `None` if the user isn't in a voice channel
            there. A user with several voice connections gets one of them.
        """
        return next(
            iter(
                self._state._voice_users.get((int(guild_id), int(user_id)), {}).values()
            ),
            None,
        )

    def get_guild_voice_states(self, guild_id: int) -> list[VoiceState]:
        """Return every cached voice state in a guild.

        Args:
            guild_id: The guild ID.

        Returns:
            One voice state per voice connection in the guild.
        """
        return list(self._voice_states.get(int(guild_id), {}).values())

    def get_channel_voice_states(self, channel_id: int | str) -> list[VoiceState]:
        """Return every cached voice state in a voice channel.

        Args:
            channel_id: The voice channel ID.

        Returns:
            One voice state per voice connection in the channel.
        """
        return list(self._state._voice_channels.get(int(channel_id), {}).values())

    def get_channel_voice_user_count(self, channel_id: int | str) -> int:
        """Return how many different users are in a voice channel, from the cache.

        A user connected more than once counts once.

        Args:
            channel_id: The voice channel ID.

        Returns:
            The number of users in the channel.
        """
        return len(
            {state.user_id for state in self.get_channel_voice_states(channel_id)}
        )

    def _voice_state_key(self, voice_state: VoiceState) -> tuple[int, str | None]:
        assert voice_state.user_id is not None
        return (voice_state.user_id, voice_state.connection_id)

    def _seed_guild_voice_states(
        self, guild_id: int, voice_states: list[dict[str, Any]]
    ) -> None:
        """Seed voice entries through the state owner."""
        for data in voice_states:
            self._state._store_voice_state({**data, "guild_id": str(guild_id)})

    def _clear_voice_tombstones(self, guild_id: int) -> None:
        """Discard departure versions for a replaced guild snapshot."""
        self._state._clear_voice_tombstones(guild_id)

    def _store_voice_state(self, data: dict[str, Any]) -> VoiceState:
        """Delegate versioned voice state to the state owner."""
        self._state.http = self._http
        return self._state._store_voice_state(data)

    # =========================================================================
    # Reaction methods
    # =========================================================================

    async def add_reaction(
        self, channel_id: int | str, message_id: int | str, emoji: str
    ) -> None:
        """Add a reaction to a message by ID.

        In a guild, adding an emoji nobody has reacted with yet needs
        `ADD_REACTIONS`, and a custom emoji also needs `USE_EXTERNAL_EMOJIS`.

        Args:
            channel_id: The ID of the channel the message is in.
            message_id: The message ID.
            emoji: A Unicode emoji, or a custom emoji as `name:id`.

        Raises:
            Forbidden: You don't have permission to add reactions.
            NotFound: The message or emoji doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        await self._http.add_reaction(channel_id, message_id, emoji)

    async def remove_reaction(
        self,
        channel_id: int | str,
        message_id: int | str,
        emoji: str,
        user_id: int | str = "@me",
    ) -> None:
        """Remove one user's reaction from a message by ID.

        Removing another user's reaction needs `MANAGE_MESSAGES`.

        Args:
            channel_id: The ID of the channel the message is in.
            message_id: The message ID.
            emoji: A Unicode emoji, or a custom emoji as `name:id`.
            user_id: The ID of the user whose reaction to remove. Defaults to
                `"@me"`, your own reaction.

        Raises:
            Forbidden: You can't remove this reaction.
            NotFound: The message or reaction doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        await self._http.delete_reaction(channel_id, message_id, emoji, user_id)

    async def clear_reactions(
        self, channel_id: int | str, message_id: int | str
    ) -> None:
        """Remove every reaction from a message.

        Needs `MANAGE_MESSAGES`.

        Args:
            channel_id: The ID of the channel the message is in.
            message_id: The message ID.

        Raises:
            Forbidden: You don't have `MANAGE_MESSAGES`.
            NotFound: The message doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        await self._http.delete_all_reactions(channel_id, message_id)

    async def clear_reaction(
        self, channel_id: int | str, message_id: int | str, emoji: str
    ) -> None:
        """Remove every reaction with one emoji from a message.

        Needs `MANAGE_MESSAGES`.

        Args:
            channel_id: The ID of the channel the message is in.
            message_id: The message ID.
            emoji: A Unicode emoji, or a custom emoji as `name:id`.

        Raises:
            Forbidden: You don't have `MANAGE_MESSAGES`.
            NotFound: The message or emoji doesn't exist.
            HTTPException: The request failed.
        """
        assert self._http is not None
        await self._http.delete_all_reactions_for_emoji(channel_id, message_id, emoji)

    def _gateway_for(self, guild_id: int | str | None = None) -> Gateway:
        """Return the connected Gateway that serves a guild, or the account."""
        if self._gateway is None or not self._gateway.is_connected:
            raise GatewayNotConnected("Gateway is not connected")
        return self._gateway

    def _require_gateway(self) -> Gateway:
        return self._gateway_for()

    async def change_presence(
        self,
        *,
        status: str = "online",
        activity: BaseActivity | dict[str, Any] | str | None | UnsetType = UNSET,
        afk: bool = False,
        since: float | None = None,
    ) -> None:
        """Change the client's status and custom status.

        Example:
            ```python
            await client.change_presence(status="idle", activity="Reading docs")
            ```

        Args:
            status: `"online"` (the default), `"idle"`, `"dnd"`, `"invisible"`
                or `"offline"` (stored as invisible).
            activity: The custom status: a string, a `CustomActivity`, or a
                mapping with `text`, `expires_at`, `emoji_id` and/or
                `emoji_name`. `None` clears it; omitting it keeps the current one.
            afk: Whether the session is marked as away. Defaults to `False`.
            since: Deprecated and ignored by Fluxer; passing it warns.

        Raises:
            ValueError: `status` isn't one of the values above, or `activity`
                is a type Fluxer can't publish (only custom status text is
                supported).
            GatewayNotConnected: The Gateway isn't connected.

        Note:
            Fluxer has no rich activities ("Playing ...", "Listening to ...");
            only a custom status can be shown.
        """
        await self._require_gateway().update_presence(
            status=status,
            activity=activity,
            afk=afk,
            since=since,
        )

    async def request_guild_members(
        self,
        guild_id: int | str,
        *,
        query: str = "",
        limit: int = 0,
        presences: bool = False,
        user_ids: list[int | str] | None = None,
        nonce: str | None = None,
    ) -> None:
        """Ask the Gateway for guild members.

        This only sends the request. Members arrive later in
        `on_guild_members_chunk` events (pages of up to 1,000) and are added to
        the cache. A full member list (empty `query`, `limit=0`, no `user_ids`)
        needs `MANAGE_ROLES`, `KICK_MEMBERS` and `BAN_MEMBERS` together, and a
        bot can request it once per guild every 30 seconds; otherwise Fluxer
        drops the request silently.

        Args:
            guild_id: The guild ID.
            query: Match members whose nickname, global name or username
                starts with this, case-insensitively. Empty matches everyone.
            limit: The most members to return, 0 to 100. `0` with a `query`
                returns 25; `0` with no query requests the full list.
            presences: Whether to include members' presences. Defaults to
                `False`.
            user_ids: Specific user IDs to fetch (at most 100). When given,
                `query` and `limit` are ignored.
            nonce: A string of up to 32 bytes echoed in each chunk, to match
                chunks to this request. A random one is used when omitted.

        Raises:
            GatewayNotConnected: The Gateway session that serves this guild
                isn't connected.
        """
        gateway = self._gateway_for(guild_id)
        nonce = nonce if nonce is not None else uuid.uuid4().hex
        self._state._track_member_request(
            int(guild_id), nonce, not query and limit == 0 and not user_ids
        )
        try:
            await gateway.request_guild_members(
                guild_id=guild_id,
                query=query,
                limit=limit,
                presences=presences,
                user_ids=user_ids,
                nonce=nonce,
            )
        except BaseException:
            self._state._cancel_member_request(int(guild_id), nonce)
            raise

    async def request_lazy_members(
        self,
        guild_id: int | str,
        *,
        ranges: list[list[int]],
        channels: dict[str, Any] | None = None,
        channel_id: int | str | None = None,
    ) -> None:
        """Subscribe to part of a channel's member list (Fluxer's Lazy Request).

        Fluxer then sends Guild Member List Update events for those positions
        in the channel's member sidebar. You need `VIEW_CHANNEL` and
        `VIEW_CHANNEL_MEMBERS` in the channel. Subscribing a channel drops any
        other member list subscription you had in the guild.

        Args:
            guild_id: The guild ID.
            ranges: Member list windows as `[start, end]` pairs, inclusive, with
                `end - start` at most 99 and `end` at most 100,000. At most 10
                per channel.
            channels: A mapping of channel ID to its own list of ranges. Pass
                this or `channel_id`, not both.
            channel_id: The channel whose member list `ranges` applies to.

        Raises:
            ValueError: Both or neither of `channels` and `channel_id` were
                given, or a range is out of bounds.
            GatewayNotConnected: The Gateway session that serves this guild
                isn't connected.
        """
        await self._gateway_for(guild_id).request_lazy_members(
            guild_id=guild_id,
            ranges=ranges,
            channels=channels,
            **({"channel_id": channel_id} if channel_id is not None else {}),
        )
        selected = channels or (
            {str(channel_id): ranges} if channel_id is not None else {}
        )
        self._state._track_member_ranges(int(guild_id), selected, ranges)

    async def request_guild_counts(self, guild_ids: list[int | str]) -> None:
        """Ask the Gateway for the member and online counts of some guilds.

        This only sends the request. When the answer arrives, the cached
        guilds' `member_count` and `online_count` are updated and
        `on_guild_counts_update` fires with the raw payload. Guilds the
        session isn't connected to, or that take longer than 2 seconds to
        answer, are left out.

        Args:
            guild_ids: The guild IDs (Fluxer uses at most 100).

        Raises:
            GatewayNotConnected: A Gateway session that serves one of the
                guilds isn't connected.
        """
        batches: dict[int, tuple[Gateway, list[int | str]]] = {}
        for guild_id in guild_ids:
            gateway = self._gateway_for(guild_id)
            batches.setdefault(id(gateway), (gateway, []))[1].append(guild_id)
        for gateway, ids in batches.values():
            await gateway.request_guild_counts(ids)

    async def request_channel_member_counts(
        self, channel_ids: list[int | str], *, guild_id: int | str
    ) -> None:
        """Ask the Gateway for the member and online counts of some channels.

        This only sends the request; the answer arrives as an
        `on_channel_member_counts_update` event with the raw payload. A channel
        is only counted when you have `VIEW_CHANNEL` and `VIEW_CHANNEL_MEMBERS`
        in it.

        Args:
            channel_ids: The channel IDs. Duplicates are removed and only the
                first 25 are sent.
            guild_id: The ID of the guild the channels are in.

        Raises:
            GatewayNotConnected: The Gateway session that serves this guild
                isn't connected.
        """
        await self._gateway_for(guild_id).request_channel_member_counts(
            channel_ids, guild_id=guild_id
        )

    async def setup_hook(self) -> None:
        """Run your async setup after login and before the Gateway connects.

        Override it to load extensions, start background tasks or open
        database connections. It runs once per `start()`, after the HTTP
        session is ready (so API calls work) and before any event is received.
        Don't wait for READY in here (for example with `wait_until_ready()`):
        it would never arrive.
        """

    # =========================================================================
    # Connection lifecycle
    # =========================================================================

    async def start(self, token: str) -> None:
        """Log in, connect to the Gateway and process events until closed.

        The async counterpart of `run()`, for when you manage the event loop
        yourself. It runs instance discovery, calls `setup_hook()`, then stays
        connected (reconnecting as needed) and calls `close()` when it stops.

        Args:
            token: The bot token. Keep it secret.

        Raises:
            HTTPException: Instance discovery or a request made while starting
                failed.
        """
        self._closed = False
        self._ready.clear()
        log.info("Logging in using static token")

        self._http = HTTPClient(
            token,
            api_url=self.api_url,
            instance_url=self.instance_url,
            max_retries=self._max_retries,
            retry_forever=self._retry_forever,
        )

        self._state.http = self._http

        self._http._state = self._state
        self._token = token
        self._prepare_gateway()

        try:
            await self._http._ensure_session()
            await self.setup_hook()
            await self._connect()
        finally:
            await self.close()

    def _prepare_gateway(self) -> None:
        """Create the Gateway session that ``start`` connects."""
        self._gateway = self._make_gateway(
            shard_id=self.shard_id,
            shard_count=self.shard_count,
            dispatch=self._dispatch,
            on_disconnect=self._state._interrupt,
            notify=self.dispatch,
        )

    def _make_gateway(
        self,
        *,
        shard_id: int | None,
        shard_count: int | None,
        dispatch: Callable[[str, Any], Coroutine[Any, Any, None]],
        on_disconnect: Callable[[], None],
        notify: Callable[..., None],
        gateway_url: str | None = None,
    ) -> Gateway:
        """Build one Gateway session for this client."""
        assert self._http is not None and self._token is not None
        return Gateway(
            http_client=self._http,
            token=self._token,
            intents=self.intents,
            dispatch=dispatch,
            on_disconnect=on_disconnect,
            notify=notify,
            debug_events=self._enable_debug_events,
            shard_id=shard_id,
            shard_count=shard_count,
            gateway_url=gateway_url,
            ignored_events=self.ignored_events,
        )

    async def _connect(self) -> None:
        """Run the Gateway session until it stops."""
        assert self._gateway is not None
        await self._gateway.connect()

    async def close(self) -> None:
        """Close the connection and clean up.

        Cancels running event handlers and pending `wait_for()` calls,
        disconnects voice, closes the Gateway and the HTTP session, and clears
        the cache.
        """
        self._closed = True
        self._ready.clear()
        for waiters in self._waiters.values():
            for future, _check in waiters:
                future.cancel()
        self._waiters.clear()
        handlers = [
            task for task in self._handler_tasks if task is not asyncio.current_task()
        ]
        for task in handlers:
            task.cancel()
        try:
            await asyncio.gather(*handlers, return_exceptions=True)
            for vc in set(self._pending_voice.values()) | set(
                self._active_voice.values()
            ):
                vc._reject_placement("Client closed during voice placement")
                await vc.disconnect()
        finally:
            self._pending_voice.clear()
            self._active_voice.clear()
            self._voice_mutations.clear()
            try:
                if self._gateway:
                    await self._gateway.close()
            finally:
                try:
                    if self._http:
                        await self._http.close()
                finally:
                    self._state.clear()

    def run(
        self,
        token: str,
        *,
        log_handler: logging.Handler | None | UnsetType = UNSET,
        log_formatter: logging.Formatter | UnsetType = UNSET,
        log_level: int | str | UnsetType = UNSET,
        root_logger: bool = False,
        use_rich: bool | None = None,
    ) -> None:
        """Run the client until it stops. This call blocks.

        The simplest way to start a bot:

        ```python
        client.run("your_token_here")
        ```

        It sets up console logging, creates an event loop with `asyncio.run()`,
        calls `start()`, and closes the client on exit, including on Ctrl+C.
        Logging is set up as with `fluxer.utils.setup_logging` unless
        `log_handler` is `None`, or your code already configured logging (for
        example with `logging.basicConfig`) and passed no `log_handler`.
        Don't call it from inside a running event loop; use `start()` there.

        Args:
            token: The bot token. Keep it secret.
            log_handler: The handler for the library's logs. `None` leaves
                logging alone; omitted uses a console handler.
            log_formatter: The formatter for that handler. Defaults to a
                coloured one.
            log_level: The level for the library's logs, such as
                `logging.DEBUG` or `"DEBUG"`. Defaults to `INFO`.
            root_logger: Whether to configure the root logger too, so your own
                loggers print through the same handler. Defaults to `False`.
            use_rich: `True` to require rich, `False` to never use it, `None`
                (the default) to use it when installed and writing to a
                terminal.
        """
        if log_handler is not None:
            level = logging.INFO if isinstance(log_level, UnsetType) else log_level
            if isinstance(log_handler, UnsetType) and _logging_configured():
                if not isinstance(log_level, UnsetType):
                    logging.getLogger(_LIBRARY_LOGGER).setLevel(
                        level.upper() if isinstance(level, str) else level
                    )
                log.debug("Logging is already configured; skipping automatic setup")
            else:
                setup_logging(
                    handler=None if isinstance(log_handler, UnsetType) else log_handler,
                    formatter=None
                    if isinstance(log_formatter, UnsetType)
                    else log_formatter,
                    level=level,
                    root=root_logger,
                    use_rich=use_rich,
                )

        async def _runner() -> None:
            try:
                await self.start(token)
            except KeyboardInterrupt:
                pass
            finally:
                if not self._closed:
                    await self.close()

        try:
            asyncio.run(_runner())
        except KeyboardInterrupt:
            log.info("Bot stopped by KeyboardInterrupt")


__all__ = ("Client",)
