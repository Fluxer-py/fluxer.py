"""Announcement channels: publishing, following, copies and message types."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

import fluxer
from fluxer.http import HTTPClient


def http_client(*responses: Any) -> tuple[HTTPClient, AsyncMock]:
    http = HTTPClient("test", api_url="https://instance.test/v1")
    mock = AsyncMock(side_effect=list(responses) or None, return_value={})
    http.request = mock  # type: ignore[method-assign]
    return http, mock


def message_payload(**extra: Any) -> dict[str, Any]:
    return {
        "id": "10",
        "channel_id": "20",
        "author": {"id": "1", "username": "author"},
        "content": "news",
        "timestamp": "2026-11-21T00:00:00Z",
        **extra,
    }


def announcement(http: HTTPClient | None = None) -> fluxer.Channel:
    return fluxer.Channel.from_data(
        {"id": "20", "type": 5, "guild_id": "1", "name": "updates"}, http
    )


@pytest.mark.asyncio
async def test_publish_posts_to_the_crosspost_route() -> None:
    http, mock = http_client(message_payload(flags=1))
    message = fluxer.Message.from_data(message_payload(), http)

    assert await message.publish() is None
    route = mock.call_args.args[0]
    assert (route.method, route.path) == (
        "POST",
        "/channels/{channel_id}/messages/{message_id}/crosspost",
    )
    assert route.params == {"channel_id": "20", "message_id": "10"}
    assert message.flags.crossposted

    mock.side_effect = None
    mock.return_value = message_payload(flags=1)
    await announcement(http).get_partial_message(11).publish()
    assert mock.call_args.args[0].params["message_id"] == "11"


def test_copy_flags_and_types() -> None:
    copy = fluxer.Message.from_data(
        message_payload(
            flags=(1 << 1) | (1 << 3),
            message_reference={"channel_id": "20", "message_id": "9", "type": 0},
        )
    )
    assert copy.flags.is_crossposted and copy.flags.source_message_deleted
    assert not copy.flags.crossposted

    follow = fluxer.Message.from_data(
        message_payload(
            type=12, content="", message_reference={"channel_id": "20", "type": 0}
        )
    )
    assert follow.type is fluxer.MessageType.channel_follow_add
    assert follow.reference is not None and follow.reference.message_id is None

    unknown = fluxer.Message.from_data(message_payload(type=99))
    assert unknown.type == 99 and not isinstance(unknown.type, fluxer.MessageType)
    assert fluxer.Message.from_data(message_payload()).type == 0


@pytest.mark.asyncio
async def test_fetch_crosspost_source() -> None:
    http, mock = http_client(
        {
            "guild": {
                "id": "1",
                "name": "Fluxer",
                "icon": None,
                "banner": None,
                "description": None,
                "features": ["VERIFIED"],
                "badge_ids": ["5"],
                "approximate_member_count": 100,
                "approximate_presence_count": None,
                "discoverable": True,
            }
        }
    )
    message = fluxer.Message.from_data(message_payload(flags=2), http)

    source = await message.fetch_crosspost_source()
    assert mock.call_args.args[0].path == (
        "/channels/{channel_id}/messages/{message_id}/crosspost-source"
    )
    assert isinstance(source, fluxer.CrosspostSourceGuild)
    assert (source.id, source.name, source.features, source.badge_ids) == (
        1,
        "Fluxer",
        ["VERIFIED"],
        [5],
    )
    assert source.approximate_member_count == 100 and source.discoverable


@pytest.mark.asyncio
async def test_follow_creates_and_fetches_the_follower_webhook() -> None:
    webhook_payload = {
        "id": "77",
        "guild_id": "2",
        "channel_id": "30",
        "name": "Fluxer #updates",
        "avatar": None,
        "type": 2,
        "user": {"id": "99", "username": "bot"},
        "source_guild": {"id": "1", "name": "Fluxer", "icon": None},
        "source_channel": {"id": "20", "name": "updates"},
    }
    http, mock = http_client({"channel_id": "20", "webhook_id": "77"}, webhook_payload)
    target = fluxer.Channel.from_data({"id": "30", "type": 0, "guild_id": "2"}, http)

    webhook = await announcement(http).follow(destination=target, reason="news")

    follow_call, fetch_call = mock.call_args_list
    route = follow_call.args[0]
    assert (route.method, route.path) == ("POST", "/channels/{channel_id}/followers")
    assert follow_call.kwargs["json"] == {"webhook_channel_id": "30"}
    assert follow_call.kwargs["reason"] == "news"
    assert fetch_call.args[0].path == "/webhooks/{webhook_id}"
    assert webhook.id == 77 and webhook.type is fluxer.WebhookType.channel_follower
    assert webhook.source_channel is not None
    assert webhook.source_channel.name == "updates"
    assert webhook.source_guild is not None and webhook.source_guild.id == 1


@pytest.mark.asyncio
async def test_follow_rejects_wrong_channels() -> None:
    http, mock = http_client()
    text = fluxer.Channel.from_data({"id": "30", "type": 0}, http)
    voice = fluxer.Channel.from_data({"id": "31", "type": 2}, http)

    with pytest.raises(TypeError):
        await text.follow(destination=30)
    with pytest.raises(TypeError):
        await announcement(http).follow(destination=voice)
    mock.assert_not_called()


@pytest.mark.asyncio
async def test_follower_stats() -> None:
    http, mock = http_client({"channel_count": 4, "guild_count": 3})
    stats = await announcement(http).follower_stats()
    assert mock.call_args.args[0].path == "/channels/{channel_id}/follower-stats"
    assert (stats.channel_count, stats.guild_count) == (4, 3)


@pytest.mark.asyncio
async def test_edit_converts_text_and_announcement() -> None:
    http, mock = http_client({"id": "20", "type": 0})
    channel = announcement(http)
    assert channel.is_announcement and channel.is_news()

    edited = await channel.edit(type=fluxer.ChannelType.GUILD_TEXT)
    assert mock.call_args.kwargs["json"] == {"type": 0}
    assert not edited.is_announcement

    with pytest.raises(ValueError):
        await channel.edit(type=fluxer.ChannelType.GUILD_VOICE)


def test_incoming_webhook_defaults() -> None:
    webhook = fluxer.Webhook.from_data(
        {"id": "1", "guild_id": "2", "channel_id": "3", "name": "hook", "token": "t"}
    )
    assert webhook.type is fluxer.WebhookType.incoming
    assert webhook.source_guild is None and webhook.source_channel is None
