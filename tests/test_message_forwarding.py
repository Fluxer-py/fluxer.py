"""Message forwarding and reference building."""

from __future__ import annotations

import json
from typing import Any, cast

import aiohttp
import pytest
from multidict import CIMultiDict

import fluxer
from fluxer.http import HTTPClient


class Response:
    def __init__(self, body: Any) -> None:
        self.status = 200
        self.reason = "OK"
        self.raw = json.dumps(body)
        self.headers = CIMultiDict({"content-type": "application/json"})

    async def __aenter__(self) -> Response:
        return self

    async def __aexit__(self, *args: Any) -> None:
        pass

    async def text(self) -> str:
        return self.raw


class Session:
    closed = False

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> Response:
        self.calls.append((method, url, kwargs))
        channel_id = url.split("/channels/")[1].split("/")[0]
        return Response(forward_payload(channel_id))


def forward_payload(channel_id: str) -> dict[str, Any]:
    # Shape of a forward from fluxer-docs/http-api/messages.mdx.
    return {
        "id": "900",
        "channel_id": channel_id,
        "author": {"id": "42", "username": "bot"},
        "type": 0,
        "flags": 0,
        "content": "",
        "timestamp": "2026-11-21T00:00:00Z",
        "edited_timestamp": None,
        "pinned": False,
        "mention_everyone": False,
        "tts": False,
        "mentions": [],
        "mention_roles": [],
        "embeds": [],
        "attachments": [],
        "stickers": [],
        "message_reference": {
            "channel_id": "20",
            "message_id": "10",
            "guild_id": "30",
            "type": 1,
        },
        "message_snapshots": [
            {"content": "original", "timestamp": "2026-11-20T00:00:00Z"}
        ],
    }


def make_http() -> tuple[HTTPClient, Session]:
    http = HTTPClient("token", api_url="https://instance.test/api/v1")
    session = Session()
    http._session = cast(aiohttp.ClientSession, session)
    return http, session


def sent_body(session: Session) -> dict[str, Any]:
    return session.calls[-1][2]["json"]


def source_message(http: HTTPClient) -> fluxer.Message:
    message = fluxer.Message.from_data(
        {
            "id": "10",
            "channel_id": "20",
            "guild_id": "30",
            "author": {"id": "1", "username": "author"},
            "content": "original",
            "timestamp": "2026-11-20T00:00:00Z",
            "attachments": [
                {
                    "id": "71",
                    "filename": "a.png",
                    "size": 1,
                    "url": "https://media.test/a.png",
                },
                {
                    "id": "72",
                    "filename": "b.png",
                    "size": 1,
                    "url": "https://media.test/b.png",
                },
            ],
        },
        http,
    )
    return message


@pytest.mark.asyncio
async def test_forward_sends_only_a_forward_reference() -> None:
    http, session = make_http()
    message = source_message(http)
    destination = fluxer.Channel(id=50, type=fluxer.ChannelType.GUILD_TEXT, _http=http)

    sent = await message.forward(destination)

    method, url, _ = session.calls[-1]
    assert method == "POST" and url.endswith("/channels/50/messages")
    assert sent_body(session) == {
        "message_reference": {
            "message_id": "10",
            "channel_id": "20",
            "guild_id": "30",
            "type": 1,
        }
    }
    assert sent.reference is not None
    assert sent.reference.type is fluxer.MessageReferenceType.forward
    assert sent.message_snapshots[0].content == "original"


@pytest.mark.asyncio
async def test_forward_selects_attachments_and_embeds() -> None:
    http, session = make_http()
    message = source_message(http)
    destination = fluxer.Channel(id=50, type=fluxer.ChannelType.GUILD_TEXT, _http=http)

    await message.forward(
        destination, attachments=[message.attachments[1], 71], embed_indices=[0]
    )

    reference = sent_body(session)["message_reference"]
    assert reference["attachment_ids"] == ["72", "71"]
    assert reference["embed_indices"] == [0]


@pytest.mark.asyncio
async def test_partial_message_forward_and_reference_kwarg() -> None:
    http, session = make_http()
    channel = fluxer.Channel(id=20, type=fluxer.ChannelType.DM, _http=http)
    partial = channel.get_partial_message(10)
    destination = fluxer.Channel(id=50, type=fluxer.ChannelType.GUILD_TEXT, _http=http)

    await partial.forward(destination)
    assert sent_body(session)["message_reference"] == {
        "message_id": "10",
        "channel_id": "20",
        "type": 1,
    }

    # A plain message passed as reference= is a reply.
    await destination.send("hi", reference=partial)
    assert sent_body(session)["message_reference"] == {
        "message_id": "10",
        "channel_id": "20",
    }


@pytest.mark.asyncio
async def test_message_send_accepts_reference_objects() -> None:
    http, session = make_http()
    message = source_message(http)

    reference = message.to_reference(type=fluxer.MessageReferenceType.forward)
    await message.send(reference=reference)
    assert sent_body(session)["message_reference"]["type"] == 1

    await message.send_to_channel(50, reference=message)
    assert session.calls[-1][1].endswith("/channels/50/messages")
    assert sent_body(session)["message_reference"] == {
        "message_id": "10",
        "channel_id": "20",
        "guild_id": "30",
    }


@pytest.mark.asyncio
async def test_reference_and_message_reference_conflict() -> None:
    http, _ = make_http()
    message = source_message(http)
    channel = fluxer.Channel(id=20, type=fluxer.ChannelType.GUILD_TEXT, _http=http)

    with pytest.raises(TypeError):
        await channel.send(reference=message, message_reference={"message_id": "1"})
    with pytest.raises(TypeError):
        await message.send(reference=message, message_reference={"message_id": "1"})
    with pytest.raises(TypeError):
        await channel.send(reference=cast(Any, 123))


def test_reference_type_parsing() -> None:
    forward = fluxer.MessageReference.from_data(
        {"channel_id": "20", "message_id": "10", "type": 1}
    )
    assert forward.type is fluxer.MessageReferenceType.forward

    reply = fluxer.MessageReference.from_data(
        {"channel_id": "20", "message_id": "10", "type": 0}
    )
    assert reply.type is fluxer.MessageReferenceType.default
    assert fluxer.MessageReferenceType.reply is fluxer.MessageReferenceType.default

    unknown = fluxer.MessageReference.from_data({"channel_id": "20", "type": 7})
    assert unknown.type == 7 and not isinstance(
        unknown.type, fluxer.MessageReferenceType
    )

    # CHANNEL_FOLLOW_ADD references a channel without a message.
    assert unknown.message_id is None
    assert unknown.to_dict() == {"channel_id": "20", "type": 7}

    omitted = fluxer.MessageReference.from_data({"message_id": "10"})
    assert omitted.type is None and omitted.channel_id is None


def test_reference_from_message_and_jump_url() -> None:
    http, _ = make_http()
    http._endpoints._values = {"webapp": "https://web.test"}
    message = source_message(http)

    reference = fluxer.MessageReference.from_message(message)
    assert reference.type is fluxer.MessageReferenceType.default
    assert reference.to_dict() == {
        "message_id": "10",
        "channel_id": "20",
        "guild_id": "30",
        "type": 0,
    }
    assert reference.jump_url == "https://web.test/channels/30/20/10"
    assert message.to_message_reference_dict() == {
        "message_id": "10",
        "channel_id": "20",
        "guild_id": "30",
    }
