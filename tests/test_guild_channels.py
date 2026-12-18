"""Creating guild channels of every Fluxer type."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

import fluxer
from fluxer.http import HTTPClient


def guild(channel_type: int) -> tuple[fluxer.Guild, AsyncMock]:
    http = HTTPClient("test", api_url="https://instance.test/v1")
    mock = AsyncMock(
        return_value={"id": "50", "type": channel_type, "guild_id": "1", "name": "x"}
    )
    http.request = mock  # type: ignore[method-assign]
    g = fluxer.Guild.from_data({"id": "1", "name": "guild", "owner_id": "9"}, http)
    return g, mock


def body(mock: AsyncMock) -> dict[str, Any]:
    route = mock.call_args.args[0]
    assert (route.method, route.path) == ("POST", "/guilds/{guild_id}/channels")
    return mock.call_args.kwargs["json"]


@pytest.mark.asyncio
async def test_text_and_announcement_channels() -> None:
    g, mock = guild(0)
    role = fluxer.Role.from_data({"id": "1", "name": "@everyone"}, guild_id=1)
    member = fluxer.Object(id=3)

    channel = await g.create_text_channel(
        "general",
        category=fluxer.Object(id=7),
        topic="hi",
        slowmode_delay=5,
        overwrites={
            role: fluxer.PermissionOverwrite(send_messages=False),
            member: fluxer.PermissionOverwrite(send_messages=True),
        },
        default_thread_slowmode_delay=10,
        reason="setup",
    )
    assert body(mock) == {
        "name": "general",
        "type": 0,
        "nsfw": False,
        "topic": "hi",
        "rate_limit_per_user": 5,
        "default_thread_rate_limit_per_user": 10,
        "parent_id": "7",
        "permission_overwrites": [
            {
                "id": "1",
                "type": 0,
                "allow": "0",
                "deny": str(int(fluxer.Permissions.SEND_MESSAGES)),
            },
            {
                "id": "3",
                "type": 1,
                "allow": str(int(fluxer.Permissions.SEND_MESSAGES)),
                "deny": "0",
            },
        ],
    }
    assert mock.call_args.kwargs["reason"] == "setup"
    assert channel.guild is g

    await g.create_text_channel("news", news=True, nsfw=True)
    assert body(mock)["type"] == 5 and body(mock)["nsfw"] is True
    await g.create_announcement_channel("updates")
    assert body(mock)["type"] == 5


@pytest.mark.asyncio
async def test_voice_category_and_link_channels() -> None:
    g, mock = guild(2)
    await g.create_voice_channel("Lounge", bitrate=96000, user_limit=5)
    assert body(mock) == {
        "name": "Lounge",
        "type": 2,
        "nsfw": False,
        "bitrate": 96000,
        "user_limit": 5,
    }

    await g.create_category("Staff")
    assert body(mock) == {"name": "Staff", "type": 4, "nsfw": False}
    assert fluxer.Guild.create_category_channel is fluxer.Guild.create_category

    await g.create_link_channel("Docs", url="https://docs.example")
    assert body(mock) == {
        "name": "Docs",
        "type": 998,
        "nsfw": False,
        "url": "https://docs.example",
    }


@pytest.mark.asyncio
async def test_forum_and_media_channels() -> None:
    g, mock = guild(15)
    forum = await g.create_forum(
        "help",
        topic="Rules",
        default_sort_order=fluxer.ForumOrderType.creation_date,
        default_reaction_emoji="👍",
        default_layout=fluxer.ForumLayoutType.list_view,
        available_tags=[fluxer.ForumTag(name="Bug")],
    )
    assert body(mock) == {
        "name": "help",
        "type": 15,
        "nsfw": False,
        "topic": "Rules",
        "default_sort_order": 1,
        "default_reaction_emoji": {"emoji_id": None, "emoji_name": "👍"},
        "default_forum_layout": 1,
        "available_tags": [
            {"name": "Bug", "moderated": False, "emoji_id": None, "emoji_name": None}
        ],
    }
    assert forum.is_forum

    await g.create_forum("gallery", media=True, default_layout=1)  # type: ignore[arg-type]
    sent = body(mock)
    assert sent["type"] == 16 and "default_forum_layout" not in sent


@pytest.mark.asyncio
async def test_http_rejects_unknown_types() -> None:
    http = HTTPClient("test", api_url="https://instance.test/v1")
    with pytest.raises(ValueError):
        await http.create_guild_channel(1, name="x", type=10)


def test_default_role_is_the_everyone_role() -> None:
    g = fluxer.Guild.from_data(
        {
            "id": "1",
            "name": "guild",
            "owner_id": "9",
            "roles": [{"id": "1", "name": "@everyone"}, {"id": "2", "name": "mod"}],
        }
    )
    assert g.default_role is not None and g.default_role.name == "@everyone"
    assert fluxer.Guild.from_data({"id": "1", "name": "g"}).default_role is None
