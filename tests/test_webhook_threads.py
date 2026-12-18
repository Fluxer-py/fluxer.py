"""Webhooks posting in threads and creating forum posts."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

import fluxer
from fluxer.http import HTTPClient


def message_payload(channel_id: str = "700") -> dict[str, Any]:
    return {
        "id": "800",
        "channel_id": channel_id,
        "author": {"id": "5", "username": "hook", "bot": True},
        "webhook_id": "5",
        "content": "hi",
        "timestamp": "2026-11-21T00:00:00Z",
    }


def webhook(response: Any = None) -> tuple[fluxer.Webhook, AsyncMock]:
    http = HTTPClient("test", api_url="https://instance.test/v1")
    mock = AsyncMock(return_value=response)
    http.request = mock  # type: ignore[method-assign]
    hook = fluxer.Webhook(
        id=5,
        guild_id=1,
        channel_id=2,
        user=None,
        name="hook",
        avatar_hash=None,
        token="secret",
    )
    hook._http = http
    return hook, mock


@pytest.mark.asyncio
async def test_send_in_thread_binds_the_thread() -> None:
    hook, mock = webhook(message_payload())
    thread = fluxer.Channel(id=700, type=fluxer.ChannelType.PUBLIC_THREAD)

    message = await hook.send("hi", thread=thread, wait=True)

    assert mock.call_args.kwargs["params"] == {"wait": "true", "thread_id": "700"}
    assert message is not None

    await message.edit(content="edited")
    assert mock.call_args.args[0].method == "PATCH"
    assert mock.call_args.kwargs["params"] == {"thread_id": "700"}

    await message.delete()
    assert mock.call_args.args[0].method == "DELETE"
    assert mock.call_args.kwargs["params"] == {"thread_id": "700"}


@pytest.mark.asyncio
async def test_send_creates_forum_post() -> None:
    hook, mock = webhook(message_payload())

    message = await hook.send(
        "first",
        thread_name="New post",
        applied_tags=[fluxer.ForumTag.from_data({"id": "9", "name": "Bug"}), 10],
        wait=True,
    )

    body = mock.call_args.kwargs["json"]
    assert body["thread_name"] == "New post"
    assert body["applied_tags"] == ["9", "10"]
    assert mock.call_args.kwargs["params"] == {"wait": "true"}
    # The new post is the message's channel.
    assert message is not None and message._thread_id == 700


@pytest.mark.asyncio
async def test_plain_send_has_no_thread_params() -> None:
    hook, mock = webhook(None)
    assert await hook.send("hi") is None
    assert mock.call_args.kwargs["params"] is None
    assert "thread_name" not in mock.call_args.kwargs["json"]

    with pytest.raises(TypeError):
        await hook.send("hi", thread=1, thread_name="x")


@pytest.mark.asyncio
async def test_message_routes_take_a_thread() -> None:
    hook, mock = webhook(message_payload())

    fetched = await hook.fetch_message(800, thread=700)
    route = mock.call_args.args[0]
    assert (route.method, route.path) == (
        "GET",
        "/webhooks/{webhook_id}/{token}/messages/{message_id}",
    )
    assert mock.call_args.kwargs["params"] == {"thread_id": "700"}
    assert fetched.content == "hi"

    await hook.edit_message(800, content="x", thread=700)
    assert mock.call_args.kwargs["params"] == {"thread_id": "700"}

    await hook.delete_message(800)
    assert mock.call_args.kwargs["params"] is None

    await hook.execute_github({}, event="ping", thread=700)
    assert mock.call_args.kwargs["params"] == {"thread_id": "700"}

    await hook.execute_slack({"text": "x"}, thread=700)
    assert mock.call_args.kwargs["params"] == {"thread_id": "700"}
