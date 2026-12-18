"""Identify `ignored_events`: Fluxer's server-side event filter."""

from typing import Any

import pytest

import fluxer
from fluxer.ext import commands
from fluxer.gateway import Gateway
from fluxer.shard import AutoShardedClient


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


def test_identify_omits_ignored_events_by_default() -> None:
    assert "ignored_events" not in make_gateway()._identify_payload()
    assert fluxer.Client().ignored_events == ()


def test_identify_sends_ignored_events() -> None:
    payload = make_gateway(
        ignored_events=("TYPING_START", "PRESENCE_UPDATE")
    )._identify_payload()
    assert payload["ignored_events"] == ["TYPING_START", "PRESENCE_UPDATE"]


def test_client_normalizes_names() -> None:
    client = fluxer.Client(
        ignored_events=["typing_start", " PRESENCE_UPDATE ", "TYPING_START"]
    )
    assert client.ignored_events == ("TYPING_START", "PRESENCE_UPDATE")


def test_client_passes_ignored_events_to_gateway() -> None:
    client = fluxer.Client(ignored_events=["TYPING_START"])
    client._http = object()  # type: ignore[assignment]
    client._token = "token"

    async def dispatch(name: str, data: Any) -> None:
        return None

    gateway = client._make_gateway(
        shard_id=None,
        shard_count=None,
        dispatch=dispatch,
        on_disconnect=lambda: None,
        notify=lambda *args, **kwargs: None,
    )
    assert gateway._identify_payload()["ignored_events"] == ["TYPING_START"]


def test_bot_and_sharded_clients_accept_ignored_events() -> None:
    bot = commands.Bot("!", ignored_events=["MESSAGE_REACTION_ADD"])
    assert bot.ignored_events == ("MESSAGE_REACTION_ADD",)
    sharded = AutoShardedClient(shard_count=2, ignored_events=["TYPING_START"])
    assert sharded.ignored_events == ("TYPING_START",)
    sharded_bot = commands.AutoShardedBot("!", ignored_events=("TYPING_START",))
    assert sharded_bot.ignored_events == ("TYPING_START",)


def test_bot_passes_max_private_channels() -> None:
    bot = commands.Bot("!", max_private_channels=5)
    assert bot._state.max_private_channels == 5


@pytest.mark.parametrize(
    ("value", "error"),
    [
        ("TYPING_START", TypeError),
        ([1], TypeError),
        ([""], ValueError),
        (["TYPING START"], ValueError),
        (["READY"], ValueError),
        (["resumed"], ValueError),
        ([f"EVENT_{n}" for n in range(257)], ValueError),
    ],
)
def test_invalid_ignored_events(value: Any, error: type[Exception]) -> None:
    with pytest.raises(error):
        fluxer.Client(ignored_events=value)


def test_256_events_allowed() -> None:
    names = [f"EVENT_{n}" for n in range(256)]
    assert len(fluxer.Client(ignored_events=names).ignored_events) == 256
