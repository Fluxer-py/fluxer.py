"""Offline tests for command argument converters and `Client.fetch_invite`."""

from __future__ import annotations

import inspect
from types import SimpleNamespace
from typing import Union, get_type_hints
from unittest.mock import AsyncMock

import pytest

import fluxer
from fluxer.ext import commands
from fluxer.ext.commands.converter import run_converter

# Shape of Fluxer's invite object (fluxer-docs/http-api/invites.mdx), trimmed to
# the fields the test reads.
INVITE_PAYLOAD = {"code": "aBc123", "type": 0, "channel": {"id": "20", "type": 0}}


def _emoji(emoji_id: int, name: str) -> SimpleNamespace:
    return SimpleNamespace(id=emoji_id, name=name)


def _ctx(**attrs: object) -> SimpleNamespace:
    defaults: dict[str, object] = {
        "bot": SimpleNamespace(_http=None),
        "guild": None,
        "channel": None,
    }
    defaults.update(attrs)
    return SimpleNamespace(**defaults)


@pytest.mark.asyncio
async def test_int_accepts_negative_numbers():
    assert await run_converter(_ctx(), int, "-5") == -5


@pytest.mark.asyncio
@pytest.mark.parametrize("argument", ["<@123>", "<#123>", "abc"])
async def test_int_rejects_mentions_and_text(argument: str):
    with pytest.raises(commands.BadArgument):
        await run_converter(_ctx(), int, argument)


@pytest.mark.asyncio
async def test_message_annotation_fetches_the_message():
    message = object()
    channel = SimpleNamespace(fetch_message=AsyncMock(return_value=message))
    ctx = _ctx(channel=channel)

    assert await run_converter(ctx, fluxer.Message, "55") is message
    channel.fetch_message.assert_awaited_once_with(55)


@pytest.mark.asyncio
@pytest.mark.parametrize("argument", ["<:party:77>", "<a:party:77>", "77", "party"])
async def test_emoji_converter_accepts_markup_id_and_name(argument: str):
    emoji = _emoji(77, "party")
    guild = SimpleNamespace(
        fetch_emojis=AsyncMock(return_value=[_emoji(1, "other"), emoji])
    )

    result = await commands.EmojiConverter().convert(_ctx(guild=guild), argument)

    assert result is emoji


@pytest.mark.asyncio
async def test_emoji_converter_reports_unknown_emoji():
    guild = SimpleNamespace(fetch_emojis=AsyncMock(return_value=[_emoji(1, "a")]))
    with pytest.raises(commands.EmojiNotFound):
        await commands.EmojiConverter().convert(_ctx(guild=guild), "<:party:77>")


@pytest.mark.asyncio
async def test_partial_emoji_converter_parses_markup():
    emoji = await commands.PartialEmojiConverter().convert(_ctx(), "<a:wave:88>")
    assert (emoji.name, emoji.id, emoji.animated) == ("wave", 88, True)


@pytest.mark.asyncio
async def test_partial_emoji_converter_keeps_unicode():
    emoji = await commands.PartialEmojiConverter().convert(_ctx(), "👍")
    assert (emoji.name, emoji.id) == ("👍", None)


@pytest.mark.asyncio
async def test_partial_emoji_converter_rejects_broken_markup():
    with pytest.raises(commands.BadArgument):
        await commands.PartialEmojiConverter().convert(_ctx(), "<:wave:abc>")


@pytest.mark.asyncio
async def test_bad_union_argument_reports_the_parameter():
    param = inspect.Parameter(
        "value", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Union[int, bool]
    )
    with pytest.raises(commands.BadUnionArgument) as info:
        await run_converter(_ctx(), Union[int, bool], "maybe", param)
    assert info.value.param is param


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "value", ["aBc123", "https://fluxer.gg/aBc123", "https://fluxer.gg/aBc123/?x=1"]
)
async def test_fetch_invite_accepts_codes_and_links(value: str):
    client = fluxer.Client()
    get_invite = AsyncMock(return_value=INVITE_PAYLOAD)
    client._http = SimpleNamespace(get_invite=get_invite)  # type: ignore[assignment]

    invite = await client.fetch_invite(value)

    get_invite.assert_awaited_once_with("aBc123")
    assert isinstance(invite, fluxer.Invite)
    assert invite.code == "aBc123"


@pytest.mark.asyncio
async def test_invite_annotation_uses_fetch_invite():
    invite = object()
    bot = SimpleNamespace(_http=None, fetch_invite=AsyncMock(return_value=invite))

    assert await run_converter(_ctx(bot=bot), fluxer.Invite, "aBc123") is invite


@pytest.mark.asyncio
async def test_invite_converter_wraps_failures():
    bot = SimpleNamespace(fetch_invite=AsyncMock(side_effect=RuntimeError("gone")))
    with pytest.raises(commands.BadInviteArgument) as info:
        await commands.InviteConverter().convert(_ctx(bot=bot), "nope")
    assert info.value.argument == "nope"


def test_converter_instances_and_greedy_survive_get_type_hints():
    """`typing` rejects non-callable hints on Python 3.10; these must stay usable."""

    async def callback(
        ctx,
        count: int,
        text: commands.clean_content(),  # type: ignore[valid-type]
        values: commands.Greedy[int],  # type: ignore[valid-type]
    ) -> None:
        pass

    hints = get_type_hints(callback)
    assert hints["count"] is int
    assert isinstance(hints["text"], commands.clean_content)
