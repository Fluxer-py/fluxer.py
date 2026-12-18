"""Signed attachment URL expiry and the refresh-urls route."""

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

import fluxer
from fluxer.http import HTTPClient
from fluxer.models import Attachment, Message

BASE = "https://media.example.test/attachments/1/2/cat.gif"


def signed(expires: datetime) -> str:
    ex = f"{int(expires.timestamp()):08x}"
    return f"{BASE}?ex={ex}&is=00000000&hm={'a' * 64}"


class FakeHTTP:
    """Answers refresh-urls the way the docs describe: one pair per URL, in order."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def refresh_attachment_urls(self, urls: list[str]) -> dict[str, Any]:
        self.calls.append(list(urls))
        return {
            "refreshed_urls": [
                {"original": url, "refreshed": url + "&new=1"} for url in urls
            ]
        }


def attachment(url: str | None, http: Any = None, **extra: Any) -> Attachment:
    payload = {
        "id": "2",
        "filename": "cat.gif",
        "size": 10,
        "url": url,
        "proxy_url": url,
        "content_type": "image/gif",
        "flags": 0,
        **extra,
    }
    return Attachment.from_data(payload, http)


def test_url_expires_at_reads_hex_expiry() -> None:
    when = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)
    assert attachment(signed(when)).url_expires_at == when


@pytest.mark.parametrize(
    "url",
    [
        BASE,
        f"{BASE}?ex=0&is=00000000&hm={'a' * 64}&uc=dp",
        f"{BASE}?ex=zzzz&is=00000000&hm=x",
        None,
    ],
)
def test_url_expires_at_none_when_not_expiring(url: str | None) -> None:
    assert attachment(url).url_expires_at is None


@pytest.mark.asyncio
async def test_http_refresh_attachment_urls_posts_documented_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = HTTPClient("token", api_url="https://api.example.test/v1")
    seen: list[Any] = []

    async def fake_request(route: Any, **kwargs: Any) -> dict[str, Any]:
        seen.append((route.method, route.path, kwargs))
        return {"refreshed_urls": []}

    monkeypatch.setattr(http, "request", fake_request)
    await http.refresh_attachment_urls(["a", "b"])
    assert seen == [
        ("POST", "/attachments/refresh-urls", {"json": {"attachment_urls": ["a", "b"]}})
    ]


@pytest.mark.asyncio
async def test_client_refresh_batches_and_dedupes() -> None:
    client: Any = fluxer.Client()
    client._http = http = FakeHTTP()
    assert await client.refresh_attachment_urls() == {}
    assert http.calls == []

    urls = [f"{BASE}?n={i}" for i in range(120)]
    result = await client.refresh_attachment_urls(*urls, urls[0])
    assert [len(batch) for batch in http.calls] == [50, 50, 20]
    assert list(result) == urls
    assert result[urls[3]] == urls[3] + "&new=1"


@pytest.mark.asyncio
async def test_attachment_refresh_updates_both_urls() -> None:
    http = FakeHTTP()
    item = attachment(signed(datetime.now(timezone.utc)), http)
    old = item.url
    assert await item.refresh() is item
    assert http.calls == [[old]]
    assert item.url == item.proxy_url == f"{old}&new=1"


@pytest.mark.asyncio
async def test_attachment_refresh_sends_distinct_proxy_url() -> None:
    http = FakeHTTP()
    item = attachment(BASE, http, proxy_url=BASE + "?p=1")
    await item.refresh()
    assert http.calls == [[BASE, BASE + "?p=1"]]
    assert item.proxy_url == BASE + "?p=1&new=1"


@pytest.mark.asyncio
async def test_attachment_refresh_needs_client_and_url() -> None:
    with pytest.raises(RuntimeError):
        await attachment(BASE).refresh()
    with pytest.raises(ValueError):
        await attachment(None, FakeHTTP()).refresh()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("offset", "refreshes"),
    [
        (timedelta(minutes=10), True),
        (timedelta(hours=-1), True),
        (timedelta(hours=20), False),
    ],
)
async def test_read_refreshes_url_close_to_expiry(
    monkeypatch: pytest.MonkeyPatch, offset: timedelta, refreshes: bool
) -> None:
    downloaded: list[str] = []

    async def fake_download(url: str) -> bytes:
        downloaded.append(url)
        return b"gif"

    monkeypatch.setattr("fluxer.models.attachment._download", fake_download)
    http = FakeHTTP()
    url = signed(datetime.now(timezone.utc) + offset)
    item = attachment(url, http)
    assert await item.read() == b"gif"
    assert len(http.calls) == (1 if refreshes else 0)
    assert downloaded == [url + "&new=1" if refreshes else url]


@pytest.mark.asyncio
async def test_read_never_refreshes_unsigned_or_detached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_download(url: str) -> bytes:
        return b"gif"

    monkeypatch.setattr("fluxer.models.attachment._download", fake_download)
    http = FakeHTTP()
    await attachment(BASE, http).read()
    await attachment(signed(datetime.now(timezone.utc))).read()
    assert http.calls == []


def test_message_attachments_keep_client() -> None:
    http: Any = FakeHTTP()
    message = Message.from_data(
        {
            "id": "3",
            "channel_id": "1",
            "author": {"id": "4", "username": "a", "discriminator": "0000"},
            "content": "",
            "timestamp": "2026-11-20T00:00:00.000Z",
            "attachments": [
                {"id": "2", "filename": "cat.gif", "size": 10, "url": BASE}
            ],
        },
        http,
    )
    assert message.attachments[0]._http is http
