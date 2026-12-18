"""Thread search and forum post data, both Fluxer-only."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

import fluxer
from fluxer.http import HTTPClient

THREADS = {"X-Fluxer-Features": "channel_threads"}


def thread(thread_id: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": thread_id,
        "type": 11,
        "guild_id": "1",
        "parent_id": "2",
        "name": f"post {thread_id}",
        "thread_metadata": {
            "archived": False,
            "auto_archive_duration": 4320,
            "archive_timestamp": "2026-11-21T00:00:00Z",
            "locked": False,
        },
        **extra,
    }


def message(message_id: str) -> dict[str, Any]:
    return {
        "id": message_id,
        "channel_id": message_id,
        "author": {"id": "3", "username": "author"},
        "content": "first",
        "timestamp": "2026-11-21T00:00:00Z",
    }


def forum(response: Any) -> tuple[fluxer.Channel, AsyncMock]:
    http = HTTPClient("test", api_url="https://instance.test/v1")
    mock = AsyncMock(return_value=response)
    http.request = mock  # type: ignore[method-assign]
    channel = fluxer.Channel.from_data({"id": "2", "type": 15, "guild_id": "1"}, http)
    return channel, mock


@pytest.mark.asyncio
async def test_search_threads_sends_query_and_parses_page() -> None:
    channel, mock = forum(
        {
            "threads": [thread("10"), thread("11")],
            "members": [
                {
                    "id": "10",
                    "user_id": "99",
                    "join_timestamp": "2026-11-21T00:00:00Z",
                    "flags": 1,
                }
            ],
            "has_more": True,
            "total_results": 7,
            "first_messages": [message("10")],
        }
    )

    result = await channel.search_threads(
        name="crash",
        tags=[fluxer.ForumTag.from_data({"id": "5", "name": "Bug"}), 6],
        tag_setting="match_all",
        archived=False,
        sort_by="creation_time",
        sort_order="asc",
        limit=10,
        offset=20,
        before=fluxer.Object(id=500),
    )

    route = mock.call_args.args[0]
    assert (route.method, route.path) == (
        "GET",
        "/channels/{channel_id}/threads/search",
    )
    assert mock.call_args.kwargs["params"] == [
        ("name", "crash"),
        ("tag", "5"),
        ("tag", "6"),
        ("tag_setting", "match_all"),
        ("archived", "false"),
        ("sort_by", "creation_time"),
        ("sort_order", "asc"),
        ("limit", 10),
        ("offset", 20),
        ("max_id", "500"),
    ]
    assert mock.call_args.kwargs["headers"] == THREADS

    assert isinstance(result, fluxer.ThreadSearchResult)
    assert not result.indexing
    assert [t.id for t in result.threads] == [10, 11]
    assert result.threads[0].me is not None and result.threads[1].me is None
    assert result.has_more and result.total_results == 7
    (first,) = result.first_messages
    assert first.channel is result.threads[0]


@pytest.mark.asyncio
async def test_search_threads_while_indexing() -> None:
    channel, mock = forum(
        {
            "code": "SEARCH_INDEX_NOT_READY",
            "message": "building",
            "documents_indexed": 0,
            "retry_after": 2,
        }
    )
    result = await channel.search_threads()
    assert mock.call_args.kwargs["params"] is None
    assert result.indexing and result.retry_after == 2.0 and result.threads == []

    with pytest.raises(ValueError):
        await channel.search_threads(limit=26)


@pytest.mark.asyncio
async def test_fetch_post_data() -> None:
    channel, mock = forum(
        {
            "threads": {
                "10": {
                    "owner": {"user": {"id": "3", "username": "author"}, "roles": []},
                    "first_message": message("10"),
                },
                "11": {"owner": None, "first_message": None},
            }
        }
    )

    data = await channel.fetch_post_data([fluxer.Object(id=10), 11])

    route = mock.call_args.args[0]
    assert (route.method, route.path) == ("POST", "/channels/{channel_id}/post-data")
    assert mock.call_args.kwargs["json"] == {"thread_ids": ["10", "11"]}
    assert data[10].owner is not None and data[10].owner.id == 3
    assert data[10].first_message is not None
    assert data[10].first_message.content == "first"
    assert data[11] == fluxer.ForumPostData()

    with pytest.raises(ValueError):
        await channel.fetch_post_data([])
