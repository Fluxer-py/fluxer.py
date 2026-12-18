"""Run several Fluxer Gateway shards from one client.

A bot session can hold at most 2,500 guilds. Sharding splits a bot's guilds
across sessions: each guild belongs to shard ``(guild_id >> 22) % shard_count``,
and events that have no guild (account, direct message, relationship and call
events) arrive only on shard 0.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections import Counter
from collections.abc import Iterable
from functools import partial
from typing import Any

from ._types import UNSET, UnsetType
from .activity import BaseActivity
from .client import Client, _validate_shard_count
from .errors import GatewayNotConnected
from .gateway import Gateway

log = logging.getLogger(__name__)

# Fluxer allows 2,500 guilds per bot shard. The automatic shard count aims lower
# so a shard has room for new guilds before Fluxer closes it with 4011.
GUILDS_PER_SHARD = 2000
# Fluxer accepts at most 256 open Gateway connections from one IP address.
MAX_SHARDS_PER_PROCESS = 256
_MAX_SHARD_COUNT = 16384


def _shard_count_for(
    guild_ids: Iterable[int], *, per_shard: int = GUILDS_PER_SHARD, minimum: int = 1
) -> int:
    """Return the smallest shard count that keeps every shard at ``per_shard`` guilds.

    Args:
        guild_ids: IDs of every guild the bot is in.
        per_shard: Most guilds one shard may hold.
        minimum: Lowest count to return.

    Returns:
        A shard count from ``minimum`` to 16,384.
    """
    ids = list(guild_ids)
    count = max(1, minimum, math.ceil(len(ids) / per_shard))
    while count < _MAX_SHARD_COUNT:
        sizes = Counter((guild_id >> 22) % count for guild_id in ids)
        if max(sizes.values(), default=0) <= per_shard:
            break
        count += 1
    return min(count, _MAX_SHARD_COUNT)


class Shard:
    """One Gateway session run by an `AutoShardedClient` (internal).

    Attributes:
        gateway: The Gateway connection of this shard.
        ready: Set once this shard's current session has received READY.
    """

    def __init__(
        self, client: AutoShardedClient, shard_id: int, gateway: Gateway
    ) -> None:
        """Wrap a shard's Gateway.

        Args:
            client: Client that owns the shard.
            shard_id: ID of the shard.
            gateway: The shard's Gateway connection.
        """
        self._client: AutoShardedClient = client
        self._id: int = shard_id
        self.gateway: Gateway = gateway
        self.ready: asyncio.Event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._stopped: bool = False

    @property
    def id(self) -> int:
        """The shard ID.

        From `0` to `shard_count - 1`.
        """
        return self._id

    def launch(self) -> None:
        """Start the shard's Gateway session in the background.

        The session runs as an asyncio task; this returns at once.
        """
        self._stopped = False
        self.ready.clear()
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        error: BaseException | None = None
        try:
            await self.gateway.connect()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Shard %d stopped with an error", self._id)
            error = exc
        self._client._shard_stopped(self, error)

    def is_running(self) -> bool:
        """Return whether the shard's Gateway task is still running.

        `False` before `launch()` and after the session ends.
        """
        return self._task is not None and not self._task.done()

    async def disconnect(self) -> None:
        """Close the shard's connection without stopping the client.

        The shard isn't restarted until `launch()` or `reconnect()` is called.
        """
        self._stopped = True
        await self.gateway.close()
        task, self._task = self._task, None
        if task is not None and task is not asyncio.current_task():
            # The task ends on its own once the socket closes; only a task
            # waiting out a reconnect delay needs cancelling.
            await asyncio.wait({task}, timeout=1.0)
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def reconnect(self) -> None:
        """Close the shard's connection if it is open, then start a new session.

        Unlike `disconnect()`, the shard is running again afterwards.
        """
        if self.is_running():
            await self.disconnect()
        self.launch()


class ShardInfo:
    """Information about, and control over, one shard of an `AutoShardedClient`.

    Get one from `AutoShardedClient.get_shard()` or `AutoShardedClient.shards`;
    don't create them yourself.

    Attributes:
        id: The shard ID.
        shard_count: The bot's total number of shards, or `None` if the client
            hasn't counted them yet.
    """

    __slots__ = ("_parent", "id", "shard_count")

    def __init__(self, parent: Shard, shard_count: int | None) -> None:
        """Wrap an internal shard.

        Args:
            parent: The internal shard object.
            shard_count: The bot's total number of shards, if known.
        """
        self._parent = parent
        self.id: int = parent.id
        self.shard_count: int | None = shard_count

    def __repr__(self) -> str:
        """Return a representation showing the shard ID and count."""
        return f"<ShardInfo id={self.id} shard_count={self.shard_count}>"

    def is_closed(self) -> bool:
        """Return whether the shard has no open Gateway connection.

        Also `True` briefly while the shard reconnects.
        """
        return not self._parent.gateway.is_connected

    @property
    def latency(self) -> float:
        """Seconds between this shard's last heartbeat and its acknowledgement.

        `float("inf")` until the first heartbeat has been acknowledged.
        """
        return self._parent.gateway.latency

    async def disconnect(self) -> None:
        """Close this shard's connection. The other shards keep running.

        Does nothing if the shard isn't running.
        """
        if not self._parent.is_running():
            return
        await self._parent.disconnect()

    async def reconnect(self) -> None:
        """Close the shard's connection and open a new session.

        The other shards keep running.
        """
        await self._parent.reconnect()

    async def connect(self) -> None:
        """Start the shard again after `disconnect()`.

        Does nothing while the shard runs.
        """
        if self._parent.is_running():
            return
        self._parent.launch()


class AutoShardedClient(Client):
    """A client that runs several Gateway shards in one process.

    Use it like [Client][fluxer.Client]; guild commands and voice go through the shard
    that owns the guild. Without ``shard_count``, the client counts the bot's
    guilds when it starts and uses enough shards to keep each one at or under
    2,000 guilds (Fluxer's limit is 2,500).

    Pass ``shard_ids`` with ``shard_count`` to run only some shards here, for
    example to split a large bot across processes. One process can run at most
    256 shards, Fluxer's limit of open Gateway connections per IP address.

    Besides the `Client` events, it fires ``on_shard_connect``,
    ``on_shard_disconnect``, ``on_shard_ready`` and ``on_shard_resumed`` with the
    shard ID. ``on_ready`` fires once, after every shard has received READY.

    Attributes:
        shard_ids: The shard IDs this client runs, or `None` for all of them.
        shard_count: The total number of shards, or `None` until the client
            starts and counts them.
        shard_connect_timeout: The most seconds to wait for a shard's READY
            before starting the next one; `None` waits as long as it takes.
    """

    def __init__(
        self,
        *,
        shard_ids: list[int] | tuple[int, ...] | None = None,
        shard_count: int | None = None,
        shard_connect_timeout: float | None = 180.0,
        **options: Any,
    ) -> None:
        """Create a sharded client.

        Args:
            shard_ids: The shard IDs to run in this process. Defaults to all of
                them. Requires `shard_count`.
            shard_count: The total number of shards. When omitted, the client
                counts the bot's guilds at startup and picks a count.
            shard_connect_timeout: The most seconds to wait for each shard's
                READY before starting the next one. Defaults to 180; `None`
                waits indefinitely.
            **options: Any keyword accepted by `Client`. `shard_id` is ignored.

        Raises:
            ValueError: `shard_ids` was given without `shard_count`, an ID is
                outside `0` to `shard_count - 1`, `shard_count` is out of range,
                or this process would run more than 256 shards.
            TypeError: `shard_ids` is not a list or tuple.
        """
        options.pop("shard_id", None)
        super().__init__(**options)
        self._init_sharding(
            shard_ids=shard_ids,
            shard_count=shard_count,
            shard_connect_timeout=shard_connect_timeout,
        )

    def _init_sharding(
        self,
        *,
        shard_ids: list[int] | tuple[int, ...] | None,
        shard_count: int | None,
        shard_connect_timeout: float | None,
    ) -> None:
        _validate_shard_count(shard_count)
        if shard_ids is not None:
            if shard_count is None:
                raise ValueError("shard_ids requires shard_count")
            if not isinstance(shard_ids, (list, tuple)):
                raise TypeError("shard_ids must be a list or a tuple")
            shard_ids = list(dict.fromkeys(shard_ids))
            if any(not 0 <= shard_id < shard_count for shard_id in shard_ids):
                raise ValueError("Every shard ID must be from 0 to shard_count - 1")
            _check_process_limit(len(shard_ids))
        elif shard_count is not None:
            _check_process_limit(shard_count)
        self.shard_id: int | None = None
        self.shard_ids: list[int] | None = (
            list(shard_ids) if shard_ids is not None else None
        )
        self.shard_count: int | None = shard_count
        self._state.shard_count = shard_count
        self.shard_connect_timeout: float | None = shard_connect_timeout
        self._shards: dict[int, Shard] = {}
        self._launching: list[int] = []
        self._stop: asyncio.Event | None = None

    # -- Shard information ---------------------------------------------------

    @property
    def latency(self) -> float:
        """The average heartbeat round trip of the running shards, in seconds.

        `float("nan")` before any shard has started.
        """
        if not self._shards:
            return float("nan")
        return sum(latency for _, latency in self.latencies) / len(self._shards)

    @property
    def latencies(self) -> list[tuple[int, float]]:
        """The heartbeat round trip of each shard, as `(shard_id, seconds)` pairs.

        One pair per shard this client runs; see `ShardInfo.latency`.
        """
        return [
            (shard_id, shard.gateway.latency)
            for shard_id, shard in self._shards.items()
        ]

    def get_shard(self, shard_id: int, /) -> ShardInfo | None:
        """Return information about one shard this client runs.

        Args:
            shard_id: The shard ID.

        Returns:
            The shard, or `None` when this client doesn't run it.
        """
        shard = self._shards.get(shard_id)
        return ShardInfo(shard, self.shard_count) if shard is not None else None

    @property
    def shards(self) -> dict[int, ShardInfo]:
        """The shards this client runs, keyed by shard ID.

        Empty until the client starts launching shards.
        """
        return {
            shard_id: ShardInfo(shard, self.shard_count)
            for shard_id, shard in self._shards.items()
        }

    # -- Routing -------------------------------------------------------------

    def _gateway_for(self, guild_id: int | str | None = None) -> Gateway:
        if guild_id is None:
            shard_id = 0 if 0 in self._shards else min(self._shards, default=0)
        else:
            shard_id = self._state._guild_shard(int(guild_id))
        shard = self._shards.get(shard_id)
        if shard is None:
            raise GatewayNotConnected(f"Shard {shard_id} does not run in this client")
        if not shard.gateway.is_connected:
            raise GatewayNotConnected(f"Shard {shard_id} is not connected")
        return shard.gateway

    async def change_presence(
        self,
        *,
        status: str = "online",
        activity: BaseActivity | dict[str, Any] | str | None | UnsetType = UNSET,
        afk: bool = False,
        since: float | None = None,
        shard_id: int | None = None,
    ) -> None:
        """Update the presence on every shard, or on one.

        Takes the same arguments as `Client.change_presence()`, plus `shard_id`.

        Args:
            status: `"online"` (the default), `"idle"`, `"dnd"`, `"invisible"`
                or `"offline"` (stored as invisible).
            activity: The custom status: a string, a `CustomActivity`, or a
                mapping with `text`, `expires_at`, `emoji_id` and/or
                `emoji_name`. `None` clears it; omitting it keeps the current one.
            afk: Whether the session is marked as away. Defaults to `False`.
            since: Deprecated and ignored by Fluxer; passing it warns.
            shard_id: Only update this shard. `None` (the default) updates
                every connected shard.

        Raises:
            ValueError: `status` or `activity` can't be published by Fluxer.
            GatewayNotConnected: The given shard, or every shard, isn't
                connected.
        """
        if shard_id is not None:
            shard = self._shards.get(shard_id)
            if shard is None or not shard.gateway.is_connected:
                raise GatewayNotConnected(f"Shard {shard_id} is not connected")
            gateways = [shard.gateway]
        else:
            gateways = [
                shard.gateway
                for shard in self._shards.values()
                if shard.gateway.is_connected
            ]
            if not gateways:
                raise GatewayNotConnected("No shard is connected")
        for gateway in gateways:
            await gateway.update_presence(
                status=status, activity=activity, afk=afk, since=since
            )

    # -- Session events ------------------------------------------------------

    def _session_events(
        self, event_name: str, events: list[tuple[str, tuple[Any, ...]]]
    ) -> list[tuple[str, tuple[Any, ...]]]:
        shard_id = self._state._dispatch_shard
        if shard_id is None:
            return super()._session_events(event_name, events)
        if event_name == "READY":
            shard = self._shards.get(shard_id)
            if shard is not None:
                shard.ready.set()
            events = [event for event in events if event[0] != "on_ready"]
            events.append(("on_shard_ready", (shard_id,)))
            if not self._ready.is_set() and self._all_ready():
                self._ready.set()
                events.append(("on_ready", ()))
        elif event_name == "RESUMED":
            events = [*events, ("on_shard_resumed", (shard_id,))]
        return events

    def _all_ready(self) -> bool:
        return all(
            shard_id in self._shards and self._shards[shard_id].ready.is_set()
            for shard_id in self._launching
        )

    async def _dispatch_shard(self, shard_id: int, event_name: str, data: Any) -> None:
        # Parsing runs synchronously at the start of _dispatch, before any other
        # shard's dispatch can interleave, so the state reads the right shard.
        self._state._dispatch_shard = shard_id
        await self._dispatch(event_name, data)

    def _notify_shard(self, shard_id: int, event_name: str, *args: Any) -> None:
        self.dispatch(event_name, *args)
        if event_name in ("on_connect", "on_disconnect"):
            self.dispatch(f"on_shard_{event_name[3:]}", shard_id)

    # -- Lifecycle -----------------------------------------------------------

    def _prepare_gateway(self) -> None:
        self._gateway = None

    async def _compute_shard_count(self) -> int:
        """Count the bot's guilds and return a shard count that fits them."""
        assert self._http is not None
        if not self._http.is_bot:
            return 1
        info = await self._http.get_gateway_bot()
        recommended = int(info.get("shards") or 1)
        guild_ids: list[int] = []
        after: str | None = None
        while True:
            page = await self._http.get_current_user_guilds(after=after, limit=200)
            guild_ids.extend(int(guild["id"]) for guild in page)
            if len(page) < 200:
                break
            after = str(page[-1]["id"])
        count = _shard_count_for(guild_ids, minimum=recommended)
        log.info("Using %d shard(s) for %d guild(s)", count, len(guild_ids))
        return count

    async def _connect(self) -> None:
        assert self._http is not None
        self._stop = stop = asyncio.Event()
        if self.shard_count is None:
            count = await self._compute_shard_count()
            if self.shard_ids is None and count > MAX_SHARDS_PER_PROCESS:
                raise RuntimeError(
                    f"The bot needs {count} shards, more than one process can run "
                    f"({MAX_SHARDS_PER_PROCESS}); pass shard_count and shard_ids"
                )
            self.shard_count = count
            self._state.shard_count = count
        shard_count = self.shard_count
        shard_ids = self.shard_ids if self.shard_ids is not None else range(shard_count)
        self._launching = list(shard_ids)
        url = (await self._http.get_gateway())["url"]

        for shard_id in self._launching:
            if stop.is_set():
                break
            gateway = self._make_gateway(
                shard_id=shard_id,
                shard_count=shard_count,
                gateway_url=url,
                dispatch=partial(self._dispatch_shard, shard_id),
                on_disconnect=partial(self._state._interrupt, shard_id),
                notify=partial(self._notify_shard, shard_id),
            )
            shard = Shard(self, shard_id, gateway)
            self._shards[shard_id] = shard
            if self._gateway is None:
                self._gateway = gateway
            log.info("Launching shard %d of %d", shard_id, shard_count)
            shard.launch()
            await self._wait_for_shard(shard, stop)

        await stop.wait()

    async def _wait_for_shard(self, shard: Shard, stop: asyncio.Event) -> None:
        """Wait for a shard's READY so shards identify one after another."""
        waiters = {
            asyncio.ensure_future(shard.ready.wait()),
            asyncio.ensure_future(stop.wait()),
        }
        try:
            done, _ = await asyncio.wait(
                waiters,
                timeout=self.shard_connect_timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not done:
                log.warning(
                    "Shard %d was not ready after %s seconds; starting the next one",
                    shard.id,
                    self.shard_connect_timeout,
                )
        finally:
            for waiter in waiters:
                waiter.cancel()
            await asyncio.gather(*waiters, return_exceptions=True)

    def _shard_stopped(self, shard: Shard, error: BaseException | None) -> None:
        """Stop the client when a shard ends without being asked to."""
        if self._closed or shard._stopped or self._stop is None:
            return
        log.error(
            "Shard %d stopped (close code %s); closing the client",
            shard.id,
            shard.gateway.close_code if error is None else repr(error),
        )
        self._stop.set()

    async def close(self) -> None:
        """Close every shard, then the client.

        Does everything `Client.close()` does after disconnecting the shards.
        """
        if self._stop is not None:
            self._stop.set()
        shards = list(self._shards.values())
        self._shards.clear()
        if shards:
            await asyncio.gather(
                *(shard.disconnect() for shard in shards), return_exceptions=True
            )
        self._gateway = None
        await super().close()


def _check_process_limit(count: int) -> None:
    if count > MAX_SHARDS_PER_PROCESS:
        raise ValueError(
            f"One process can run at most {MAX_SHARDS_PER_PROCESS} shards "
            "(Fluxer's per-IP connection limit); split them with shard_ids"
        )


__all__ = ("AutoShardedClient", "ShardInfo")
