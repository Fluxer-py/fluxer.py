"""Gateway sharding: identify payloads, shard-scoped state and AutoShardedClient."""

import asyncio
from typing import Any

import pytest

import fluxer
from fluxer.ext import commands
from fluxer.gateway import Gateway
from fluxer.models import Guild
from fluxer.shard import AutoShardedClient, ShardInfo, _shard_count_for
from fluxer.state import ConnectionState

BOT_USER = {"id": "1", "username": "bot", "discriminator": "0000", "bot": True}


def guild_id(n: int) -> int:
    """A guild ID whose shard is ``n % shard_count``."""
    return n << 22


def ready(shard: list[int], guild_ids: list[int], **extra: Any) -> dict[str, Any]:
    return {
        "session_id": f"session-{shard[0]}",
        "user": BOT_USER,
        "guilds": [{"id": str(g), "unavailable": True} for g in guild_ids],
        "private_channels": [],
        "shard": shard,
        **extra,
    }


# -- Identify ------------------------------------------------------------------


def make_gateway(**kwargs: Any) -> Gateway:
    async def dispatch(name: str, data: Any) -> None:
        return None

    return Gateway(
        http_client=object(),  # type: ignore[arg-type]
        token="token",
        intents=fluxer.Intents.default(),
        dispatch=dispatch,
        **kwargs,
    )


@pytest.mark.asyncio
async def test_identify_sends_shard_pair_only_when_sharded() -> None:
    assert "shard" not in make_gateway()._identify_payload()
    payload = make_gateway(shard_id=1, shard_count=4)._identify_payload()
    assert payload["shard"] == [1, 4]
    assert payload["token"] == "token"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"shard_id": 0},
        {"shard_count": 2},
        {"shard_id": 2, "shard_count": 2},
        {"shard_id": -1, "shard_count": 2},
        {"shard_id": 0, "shard_count": 0},
        {"shard_id": 0, "shard_count": 16385},
    ],
)
def test_client_rejects_bad_shard_pairs(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        fluxer.Client(**kwargs)


def test_client_and_bot_keep_shard_pair() -> None:
    client = fluxer.Client(shard_id=1, shard_count=3)
    assert (client.shard_id, client.shard_count) == (1, 3)
    assert client._state.shard_count == 3
    bot = commands.Bot("!", shard_id=2, shard_count=3)
    assert (bot.shard_id, bot.shard_count) == (2, 3)


def test_guild_shard_id() -> None:
    state = ConnectionState(shard_count=3)
    guild = Guild.from_data({"id": str(guild_id(5)), "name": "g"})
    guild._state = state
    assert guild.shard_id == 5 % 3
    state.shard_count = None
    assert guild.shard_id == 0


# -- Shard count ---------------------------------------------------------------


def test_shard_count_for_targets_two_thousand_per_shard() -> None:
    assert _shard_count_for([]) == 1
    assert _shard_count_for([guild_id(n) for n in range(2000)]) == 1
    assert _shard_count_for([guild_id(n) for n in range(4500)]) == 3
    # Every ID lands on an even shard at 2 shards, so 2 is not enough.
    assert _shard_count_for([guild_id(2 * n) for n in range(3000)]) == 3
    assert _shard_count_for([guild_id(1)], minimum=4) == 4


class PagedHTTP:
    is_bot = True

    def __init__(self, guild_ids: list[int], shards: int = 1) -> None:
        self.guild_ids = guild_ids
        self.shards = shards
        self.pages: list[Any] = []

    async def get_gateway_bot(self) -> dict[str, Any]:
        return {"url": "wss://gateway.example.test", "shards": self.shards}

    async def get_gateway(self) -> dict[str, Any]:
        return await self.get_gateway_bot()

    async def get_current_user_guilds(
        self, *, after: str | None = None, limit: int | None = None
    ) -> list[dict[str, Any]]:
        self.pages.append(after)
        start = 0 if after is None else self.guild_ids.index(int(after)) + 1
        return [{"id": str(g)} for g in self.guild_ids[start : start + (limit or 200)]]

    async def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_compute_shard_count_pages_guilds() -> None:
    client = AutoShardedClient()
    ids = [guild_id(n) for n in range(4500)]
    client._http = http = PagedHTTP(ids)  # type: ignore[assignment]
    assert await client._compute_shard_count() == 3
    assert len(http.pages) == 23 and http.pages[1] == str(ids[199])

    client._http = PagedHTTP([guild_id(1)], shards=2)  # type: ignore[assignment]
    assert await client._compute_shard_count() == 2

    user_http = PagedHTTP(ids)
    user_http.is_bot = False
    client._http = user_http  # type: ignore[assignment]
    assert await client._compute_shard_count() == 1


# -- State ---------------------------------------------------------------------


def test_ready_on_one_shard_keeps_other_shards() -> None:
    state = ConnectionState(shard_count=2)
    state._dispatch_shard = 0
    state._parse_dispatch(
        "READY",
        ready(
            [0, 2],
            [guild_id(0), guild_id(2)],
            private_channels=[{"id": "99", "type": 1, "recipients": []}],
        ),
    )
    state._dispatch_shard = 1
    state._parse_dispatch("READY", ready([1, 2], [guild_id(1)]))
    assert set(state.guilds) == {guild_id(0), guild_id(2), guild_id(1)}
    assert 99 in state.channels

    state._dispatch_shard = 0
    state._parse_dispatch("READY", ready([0, 2], [guild_id(4)]))
    assert set(state.guilds) == {guild_id(4), guild_id(1)}
    assert 99 not in state.channels
    assert state.user is not None and state.user.id == 1


def test_interrupt_is_scoped_to_one_shard() -> None:
    state = ConnectionState(shard_count=2)
    state._parse_dispatch("READY", ready([0, 2], [guild_id(0), guild_id(1)]))
    for guild in state.guilds.values():
        guild._member_cache_complete = True
    state._member_ranges[guild_id(0)] = (5, [[0, 99]])
    state._member_ranges[guild_id(1)] = (6, [[0, 99]])
    state._interrupt(1)
    assert state.guilds[guild_id(0)]._member_cache_complete is True
    assert state.guilds[guild_id(1)]._member_cache_complete is False
    assert list(state._member_ranges) == [guild_id(0)]


# -- AutoShardedClient ---------------------------------------------------------


class FakeGateway:
    def __init__(self, **kwargs: Any) -> None:
        self.shard_id: int = kwargs["shard_id"]
        self.shard_count: int = kwargs["shard_count"]
        self.gateway_url = kwargs.get("gateway_url")
        self.dispatch = kwargs["dispatch"]
        self.notify = kwargs["notify"]
        self.on_disconnect = kwargs["on_disconnect"]
        self.is_connected = False
        self.latency = 0.1 * (self.shard_id + 1)
        self.close_code: int | None = None
        self.sent: list[tuple[str, Any]] = []
        self._closed = asyncio.Event()
        self.guilds: list[int] = []
        self.connects = 0

    async def connect(self) -> None:
        self.connects += 1
        self._closed.clear()
        self.is_connected = True
        self.notify("on_connect")
        try:
            await self.dispatch(
                "READY", ready([self.shard_id, self.shard_count], self.guilds)
            )
            await self._closed.wait()
        finally:
            self.notify("on_disconnect")

    async def close(self) -> None:
        self.is_connected = False
        self._closed.set()

    async def update_presence(self, **kwargs: Any) -> None:
        self.sent.append(("presence", kwargs))

    async def request_guild_members(self, **kwargs: Any) -> None:
        self.sent.append(("members", kwargs["guild_id"]))

    async def request_guild_counts(self, guild_ids: list[Any]) -> None:
        self.sent.append(("counts", list(guild_ids)))


async def settle() -> None:
    """Let scheduled event handlers run."""
    for _ in range(5):
        await asyncio.sleep(0)


async def run_sharded(
    client: AutoShardedClient, guild_ids: list[int]
) -> tuple[asyncio.Task[None], dict[int, FakeGateway], list[tuple[str, Any]]]:
    gateways: dict[int, FakeGateway] = {}
    events: list[tuple[str, Any]] = []

    def make(**kwargs: Any) -> FakeGateway:
        gateway = FakeGateway(**kwargs)
        gateway.guilds = [
            g
            for g in guild_ids
            if (g >> 22) % kwargs["shard_count"] == kwargs["shard_id"]
        ]
        gateways[gateway.shard_id] = gateway
        return gateway

    for name in (
        "on_ready",
        "on_shard_ready",
        "on_shard_connect",
        "on_shard_disconnect",
        "on_shard_resumed",
        "on_resumed",
    ):

        async def handler(*args: Any, _name: str = name) -> None:
            events.append((_name, args))

        client.add_listener(handler, name)
    client._http = PagedHTTP(guild_ids)  # type: ignore[assignment]
    client._token = "token"
    client._make_gateway = make  # type: ignore[method-assign]
    task = asyncio.create_task(client._connect())
    await asyncio.wait_for(client.wait_until_ready(), 2)
    await settle()
    return task, gateways, events


@pytest.mark.asyncio
async def test_auto_sharded_client_launches_every_shard() -> None:
    client = AutoShardedClient(shard_count=2)
    ids = [guild_id(n) for n in range(4)]
    task, gateways, events = await run_sharded(client, ids)

    assert sorted(gateways) == [0, 1]
    assert all(g.gateway_url == "wss://gateway.example.test" for g in gateways.values())
    names = [name for name, _ in events]
    assert names.count("on_shard_ready") == 2
    assert names.count("on_ready") == 1
    assert ("on_shard_connect", (0,)) in events and ("on_shard_connect", (1,)) in events
    assert set(client._guilds) == set(ids)
    assert client.get_guild(guild_id(3)).shard_id == 1  # type: ignore[union-attr]

    assert sorted(client.shards) == [0, 1]
    info = client.get_shard(1)
    assert isinstance(info, ShardInfo) and info.shard_count == 2
    assert client.get_shard(5) is None
    assert client.latencies == [(0, pytest.approx(0.1)), (1, pytest.approx(0.2))]
    assert client.latency == pytest.approx(0.15)

    await client.close()
    await asyncio.wait_for(task, 2)


@pytest.mark.asyncio
async def test_commands_go_to_the_owning_shard() -> None:
    client = AutoShardedClient(shard_count=2)
    task, gateways, _ = await run_sharded(client, [guild_id(n) for n in range(4)])

    await client.request_guild_members(guild_id(3))
    await client.request_guild_counts([guild_id(0), guild_id(1), guild_id(2)])
    assert gateways[1].sent == [
        ("members", guild_id(3)),
        ("counts", [guild_id(1)]),
    ]
    assert gateways[0].sent == [("counts", [guild_id(0), guild_id(2)])]

    await client.change_presence(status="idle", shard_id=1)
    assert gateways[1].sent[-1][1]["status"] == "idle"
    assert len(gateways[0].sent) == 1
    await client.change_presence(status="dnd")
    assert gateways[0].sent[-1][1]["status"] == "dnd"

    await client.close()
    await asyncio.wait_for(task, 2)


@pytest.mark.asyncio
async def test_shard_disconnect_and_reconnect() -> None:
    client = AutoShardedClient(shard_count=2)
    task, gateways, events = await run_sharded(client, [])
    info = client.get_shard(1)
    assert info is not None and not info.is_closed()

    await info.disconnect()
    assert info.is_closed()
    assert not task.done()  # the other shard keeps the client running
    await settle()
    assert ("on_shard_disconnect", (1,)) in events
    with pytest.raises(fluxer.GatewayNotConnected):
        await client.change_presence(shard_id=1)

    await info.connect()
    await settle()
    assert gateways[1].connects == 2 and not info.is_closed()

    await client.close()
    await asyncio.wait_for(task, 2)


@pytest.mark.asyncio
async def test_shard_resumed_event() -> None:
    client = AutoShardedClient(shard_count=2)
    task, gateways, events = await run_sharded(client, [])
    await gateways[1].dispatch("RESUMED", {})
    await settle()
    assert ("on_resumed", ()) in events and ("on_shard_resumed", (1,)) in events
    await client.close()
    await asyncio.wait_for(task, 2)


@pytest.mark.asyncio
async def test_fatal_shard_stop_closes_client() -> None:
    client = AutoShardedClient(shard_count=2)
    task, gateways, _ = await run_sharded(client, [])
    gateways[0].close_code = 4011
    await gateways[0].close()  # the fake's connect() returns as after a fatal close
    await asyncio.wait_for(task, 2)
    await client.close()


@pytest.mark.asyncio
async def test_shard_ids_runs_only_some_shards() -> None:
    client = AutoShardedClient(shard_ids=[2], shard_count=3)
    task, gateways, events = await run_sharded(client, [guild_id(n) for n in range(6)])
    assert list(gateways) == [2]
    assert set(client._guilds) == {guild_id(2), guild_id(5)}
    assert [name for name, _ in events].count("on_ready") == 1
    with pytest.raises(fluxer.GatewayNotConnected):
        await client.request_guild_members(guild_id(0))
    await client.close()
    await asyncio.wait_for(task, 2)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"shard_ids": [0]},
        {"shard_ids": [3], "shard_count": 3},
        {"shard_ids": list(range(257)), "shard_count": 300},
        {"shard_count": 300},
        {"shard_count": 0},
    ],
)
def test_auto_sharded_client_validates_options(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        AutoShardedClient(**kwargs)


def test_auto_sharded_bot() -> None:
    bot = commands.AutoShardedBot("!", shard_ids=[0, 1], shard_count=4)
    assert isinstance(bot, commands.Bot) and isinstance(bot, AutoShardedClient)
    assert bot.shard_ids == [0, 1] and bot.shard_count == 4
    assert bot.shard_id is None
    assert bot.command_prefix == "!"
