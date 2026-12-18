"""Forum and media channels: fields, tags, posts and post edits."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest

import fluxer
from fluxer.http import HTTPClient

THREADS = {"X-Fluxer-Features": "channel_threads"}


def forum_payload(**extra: Any) -> dict[str, Any]:
    # The example forum channel from fluxer-docs/http-api/forums.mdx.
    return {
        "id": "1501314428688998300",
        "type": 15,
        "guild_id": "1501314428688990000",
        "name": "help",
        "position": 4,
        "permission_overwrites": [],
        "parent_id": None,
        "last_message_id": "1501320250000000000",
        "last_pin_timestamp": None,
        "topic": "One question per post",
        "nsfw": False,
        "nsfw_override": None,
        "content_warning_level": 0,
        "content_warning_text": None,
        "rate_limit_per_user": 0,
        "flags": 16,
        "default_auto_archive_duration": None,
        "default_thread_rate_limit_per_user": 0,
        "available_tags": [
            {
                "id": "1501314428688998301",
                "name": "Solved",
                "moderated": False,
                "emoji_id": None,
                "emoji_name": None,
            }
        ],
        "default_reaction_emoji": None,
        "default_sort_order": None,
        "default_tag_setting": "match_some",
        "default_forum_layout": 0,
        **extra,
    }


def post_payload(**extra: Any) -> dict[str, Any]:
    return {
        "id": "700",
        "type": 11,
        "guild_id": "1501314428688990000",
        "parent_id": "1501314428688998300",
        "owner_id": "3",
        "name": "How do I?",
        "flags": 0,
        "applied_tags": ["1501314428688998301"],
        "member_ids_preview": ["3"],
        "thread_metadata": {
            "archived": False,
            "auto_archive_duration": 4320,
            "archive_timestamp": "2026-11-21T00:00:00Z",
            "locked": False,
            "create_timestamp": "2026-11-21T00:00:00Z",
        },
        "message": {
            "id": "700",
            "channel_id": "700",
            "author": {"id": "3", "username": "author"},
            "content": "first",
            "timestamp": "2026-11-21T00:00:00Z",
        },
        **extra,
    }


def http_client(response: Any = None) -> tuple[HTTPClient, AsyncMock]:
    http = HTTPClient("test", api_url="https://instance.test/v1")
    mock = AsyncMock(return_value=response if response is not None else {})
    http.request = mock  # type: ignore[method-assign]
    return http, mock


def test_forum_fields_parse() -> None:
    forum = fluxer.Channel.from_data(
        forum_payload(
            default_reaction_emoji={"emoji_id": None, "emoji_name": "👍"},
            default_sort_order=1,
            default_forum_layout=2,
        )
    )
    assert forum.is_forum and not forum.is_media()
    assert isinstance(forum.flags, fluxer.ChannelFlags)
    assert forum.flags.require_tag and not forum.flags.pinned
    assert forum.flags == 16
    assert forum.default_tag_setting == "match_some"
    assert forum.default_sort_order is fluxer.ForumOrderType.creation_date
    assert forum.default_layout is fluxer.ForumLayoutType.gallery_view
    assert forum.default_thread_slowmode_delay == 0
    assert forum.default_reaction_emoji is not None
    assert forum.default_reaction_emoji.name == "👍"

    (tag,) = forum.available_tags
    assert isinstance(tag, fluxer.ForumTag)
    assert (tag.id, tag.name, tag.moderated, tag.emoji) == (
        1501314428688998301,
        "Solved",
        False,
        None,
    )
    assert forum.get_tag(tag.id) is tag
    assert forum.get_tag(1) is None


def test_media_channel_and_omitted_fields() -> None:
    media = fluxer.Channel.from_data(
        {"id": "5", "type": 16, "flags": 1 << 15, "default_sort_order": 9}
    )
    assert media.is_forum and media.is_media()
    assert media.flags.hide_media_download_options
    assert media.default_sort_order == 9
    assert media.default_layout is fluxer.ForumLayoutType.not_set
    assert media.available_tags == [] and media.default_reaction_emoji is None

    text = fluxer.Channel.from_data({"id": "6", "type": 0})
    assert not text.is_forum and text.default_sort_order is None
    assert int(text.flags) == 0


def test_post_fields_parse() -> None:
    post = fluxer.Channel.from_data(post_payload(flags=2))
    assert post.is_thread and post.flags.pinned
    assert post.applied_tags == [1501314428688998301]
    assert post.member_ids_preview == [3]


def test_forum_tag_serialization() -> None:
    assert fluxer.ForumTag(name="Bug", emoji="🐛").to_dict() == {
        "name": "Bug",
        "moderated": False,
        "emoji_id": None,
        "emoji_name": "🐛",
    }
    custom = fluxer.ForumTag(name="Hot", emoji="<a:fire:55>", moderated=True)
    assert custom.emoji is not None and custom.emoji.animated
    assert custom.to_dict() == {
        "name": "Hot",
        "moderated": True,
        "emoji_id": "55",
        "emoji_name": None,
    }
    parsed = fluxer.ForumTag.from_data(
        {"id": "9", "name": "Hot", "moderated": True, "emoji_id": "55"}
    )
    assert parsed.to_dict()["id"] == "9"
    assert parsed == fluxer.ForumTag.from_data({"id": "9", "name": "other"})
    with pytest.raises(TypeError):
        fluxer.ForumTag(name="x", emoji=5)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_create_post_sends_forum_body() -> None:
    http, mock = http_client(post_payload())
    forum = fluxer.Channel.from_data(forum_payload(), http)

    result = await forum.create_post(
        name="How do I?",
        content="first",
        embed=fluxer.Embed(title="details"),
        applied_tags=[forum.available_tags[0], 42],
        suppress_embeds=True,
        auto_archive_duration=1440,
        slowmode_delay=5,
        reason="post",
    )

    route = mock.call_args.args[0]
    assert (route.method, route.path) == ("POST", "/channels/{channel_id}/threads")
    body = mock.call_args.kwargs["json"]
    assert body["name"] == "How do I?"
    assert body["auto_archive_duration"] == 1440
    assert body["rate_limit_per_user"] == 5
    assert body["applied_tags"] == ["1501314428688998301", "42"]
    assert body["message"]["content"] == "first"
    assert body["message"]["flags"] == 1 << 2
    assert body["message"]["embeds"][0]["title"] == "details"
    assert "type" not in body
    assert mock.call_args.kwargs["headers"] == THREADS
    assert mock.call_args.kwargs["reason"] == "post"

    assert isinstance(result, fluxer.ThreadWithMessage)
    thread, message = result
    assert thread.id == 700 and thread.is_thread
    assert message.id == 700 and message.content == "first"
    assert message.channel is thread


@pytest.mark.asyncio
async def test_create_post_with_files_is_multipart() -> None:
    http, mock = http_client(post_payload())
    forum = fluxer.Channel.from_data(forum_payload(), http)

    await forum.create_post(
        name="Logs", file=fluxer.File(b"abc", filename="log.txt", description="log")
    )

    form = mock.call_args.kwargs["data"]()
    payload = json.loads(form._fields[0][2])
    assert payload["message"]["attachments"] == [
        {"id": 0, "filename": "log.txt", "description": "log"}
    ]
    assert form._fields[1][2] == b"abc"


@pytest.mark.asyncio
async def test_threads_and_posts_reject_the_wrong_channel() -> None:
    http, mock = http_client()
    forum = fluxer.Channel.from_data(forum_payload(), http)
    text = fluxer.Channel.from_data({"id": "6", "type": 0}, http)

    with pytest.raises(TypeError, match="create_post"):
        await forum.create_thread(name="x")
    with pytest.raises(TypeError):
        await text.create_post(name="x", content="y")
    mock.assert_not_called()


@pytest.mark.asyncio
async def test_forum_edit_fields() -> None:
    http, mock = http_client(forum_payload())
    forum = fluxer.Channel.from_data(forum_payload(), http)

    await forum.edit(
        available_tags=[forum.available_tags[0], fluxer.ForumTag(name="New")],
        default_reaction_emoji="👍",
        default_layout=fluxer.ForumLayoutType.list_view,
        default_sort_order=None,
        default_tag_setting="match_all",
        require_tag=False,
    )
    body = mock.call_args.kwargs["json"]
    assert body["available_tags"] == [
        {
            "name": "Solved",
            "moderated": False,
            "emoji_id": None,
            "emoji_name": None,
            "id": "1501314428688998301",
        },
        {"name": "New", "moderated": False, "emoji_id": None, "emoji_name": None},
    ]
    assert body["default_reaction_emoji"] == {"emoji_id": None, "emoji_name": "👍"}
    assert body["default_forum_layout"] == 1
    assert body["default_sort_order"] is None
    assert body["default_tag_setting"] == "match_all"
    assert body["flags"] == 0

    # Leaving a flag argument as it is sends no flags.
    await forum.edit(require_tag=True, default_reaction_emoji=None)
    body = mock.call_args.kwargs["json"]
    assert "flags" not in body
    assert body["default_reaction_emoji"] is None


@pytest.mark.asyncio
async def test_post_edit_pins_and_tags() -> None:
    http, mock = http_client(post_payload(flags=2))
    post = fluxer.Channel.from_data(post_payload(), http)

    edited = await post.edit(pinned=True, applied_tags=[7, 8])
    body = mock.call_args.kwargs["json"]
    assert body == {"flags": 2, "applied_tags": ["7", "8"]}
    assert edited.flags.pinned


@pytest.mark.asyncio
async def test_tag_routes() -> None:
    created = forum_payload(
        available_tags=[
            {"id": "1", "name": "Solved", "moderated": False},
            {"id": "2", "name": "Bug", "moderated": True, "emoji_name": "🐛"},
        ]
    )
    http, mock = http_client(created)
    forum = fluxer.Channel.from_data(forum_payload(), http)

    tag = await forum.create_tag(name="Bug", emoji="🐛", moderated=True, reason="r")
    route = mock.call_args.args[0]
    assert (route.method, route.path) == ("POST", "/channels/{channel_id}/tags")
    assert mock.call_args.kwargs["json"] == {
        "name": "Bug",
        "moderated": True,
        "emoji_id": None,
        "emoji_name": "🐛",
    }
    assert mock.call_args.kwargs["reason"] == "r"
    assert (tag.id, tag.name, tag.moderated) == (2, "Bug", True)
    assert [t.id for t in forum.available_tags] == [1, 2]

    await forum.edit_tag(tag, name="Bug", moderated=True)
    route = mock.call_args.args[0]
    assert (route.method, route.path) == ("PUT", "/channels/{channel_id}/tags/{tag_id}")
    assert route.params["tag_id"] == "2"

    mock.return_value = forum_payload(available_tags=[])
    await forum.delete_tag(2)
    route = mock.call_args.args[0]
    assert route.method == "DELETE" and route.params["tag_id"] == "2"
    assert forum.available_tags == []
