"""The `Attachment` model for files attached to messages, with download helpers."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import IO, TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

from ..asset import _download, _url_filename, _write
from ..file import File
from ..flags import AttachmentFlags

if TYPE_CHECKING:
    from ..http import HTTPClient

# Fluxer recommends signing a URL again once it has less than an hour left.
_REFRESH_MARGIN = timedelta(hours=1)


def _signed_url_expiry(url: str | None) -> datetime | None:
    """Return when a signed attachment URL expires, from its ``ex`` parameter.

    Args:
        url: An attachment URL as Fluxer issued it.

    Returns:
        The expiry in UTC, or None for an unsigned URL, a URL that never
        expires (``ex=0``) or a malformed ``ex`` value.
    """
    if not url:
        return None
    values = parse_qs(urlsplit(url).query).get("ex")
    if not values:
        return None
    try:
        seconds = int(values[0], 16)
    except ValueError:
        return None
    if seconds <= 0:
        return None
    return datetime.fromtimestamp(seconds, tz=timezone.utc)


@dataclass(slots=True)
class Attachment:
    """A file attached to a message.

    You get these from `Message.attachments`; don't create them yourself. To
    upload a file, send a `File` instead.

    Attributes:
        id: The attachment's ID.
        filename: The file's name.
        size: The file's size in bytes.
        url: The URL to download the file from, or `None` once the attachment has
            expired. On instances that sign attachment URLs it stops working
            after about a day; see `url_expires_at` and `refresh()`.
        proxy_url: The Media Proxy URL for the file. Fluxer sends the same value
            as `url`. `None` if the payload didn't include it.
        width: The image or video width in pixels, or `None` for other files.
        height: The image or video height in pixels, or `None` for other files.
        content_type: The media type Fluxer detected, such as `image/png`, or
            `None` if unknown.
        description: The file's alt text, or `None` if it has none.
        ephemeral: Whether the payload marks the attachment as ephemeral.
            `False` when the field is missing.
        title: The file's display title, or `None` if it has none.
        content_hash: A hash of the file's contents, or `None` if not sent.
        placeholder: An encoded placeholder image shown while the file loads, or
            `None` if not sent.
        flags: The attachment's flags, such as whether it is a spoiler.
        nsfw: Whether media inspection marked the file as explicit, or `None`
            when the payload didn't say.
        duration: The audio or video length in seconds, or `None` for other
            files.
        waveform: The voice message waveform, base64-encoded, or `None` for
            other files.
        expires_at: When the attachment expires, as the ISO 8601 string Fluxer
            sent, or `None` if it doesn't expire.
        expired: `True` once the attachment has expired; `None` when the payload
            didn't include the field.

    Note:
        Attachments parsed from a message keep a client reference, so `read()`,
        `save()` and `to_file()` sign the URL again through `refresh()` when it
        has less than an hour left.
    """

    id: int
    filename: str
    size: int
    url: str | None
    proxy_url: str | None = None
    width: int | None = None
    height: int | None = None
    content_type: str | None = None
    description: str | None = None
    ephemeral: bool = False

    title: str | None = None
    content_hash: str | None = None
    placeholder: str | None = None
    flags: AttachmentFlags = field(default_factory=AttachmentFlags)
    nsfw: bool | None = None
    duration: int | None = None
    waveform: str | None = None
    expires_at: str | None = None
    expired: bool | None = None
    _http: HTTPClient | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Normalize an integer flag mask supplied to the constructor."""
        self.flags = AttachmentFlags(self.flags)

    def is_spoiler(self) -> bool:
        """Return whether the attachment is marked as a spoiler.

        Returns:
            `True` if the spoiler flag is set.
        """
        return self.flags.is_spoiler

    @property
    def url_expires_at(self) -> datetime | None:
        """When the signed `url` stops working, in UTC.

        `None` when the instance doesn't sign attachment URLs or the URL never
        expires.
        """
        return _signed_url_expiry(self.url)

    async def refresh(self) -> Attachment:
        """Sign `url` and `proxy_url` again so they keep working.

        Fluxer attachment URLs are valid for about a day. This updates both
        URLs in place.

        Returns:
            This attachment, with refreshed URLs.

        Raises:
            ValueError: The attachment has no URL.
            RuntimeError: The attachment has no client to make the request with.
            HTTPException: Refreshing the URLs failed.
        """
        if not self.url:
            raise ValueError("The attachment has no URL to refresh")
        if self._http is None:
            raise RuntimeError(
                "This attachment has no client attached; "
                "use Client.refresh_attachment_urls instead"
            )
        urls = [self.url]
        if self.proxy_url and self.proxy_url != self.url:
            urls.append(self.proxy_url)
        data = await self._http.refresh_attachment_urls(urls)
        results = [
            item.get("refreshed") or original
            for original, item in zip(urls, data.get("refreshed_urls", []))
        ]
        if not results:
            return self
        old_url = self.url
        self.url = results[0]
        if len(results) > 1:
            self.proxy_url = results[1]
        elif self.proxy_url == old_url:
            self.proxy_url = self.url
        return self

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> Attachment:
        """Build an attachment from a message attachment payload.

        Args:
            data: The attachment payload.
            http: The HTTP client `refresh()` uses, or `None` for an unbound
                attachment.

        Returns:
            The parsed attachment.
        """
        return cls(
            id=int(data["id"]),
            filename=data["filename"],
            size=int(data["size"]),
            url=data["url"],
            proxy_url=data.get("proxy_url"),
            width=int(data["width"]) if data.get("width") is not None else None,
            height=int(data["height"]) if data.get("height") is not None else None,
            content_type=data.get("content_type"),
            description=data.get("description"),
            ephemeral=data.get("ephemeral", False),
            title=data.get("title", None),
            content_hash=data.get("content_hash", None),
            placeholder=data.get("placeholder", None),
            flags=AttachmentFlags(data.get("flags", 0)),
            nsfw=data.get("nsfw", None),
            duration=data.get("duration", None),
            waveform=data.get("waveform", None),
            expires_at=data.get("expires_at", None),
            expired=data.get("expired", None),
            _http=http,
        )

    def _download_url(self, use_cached: bool) -> str:
        url = self.proxy_url if use_cached and self.proxy_url else self.url
        if not url:
            raise ValueError("The attachment has no URL to download")
        return url

    async def read(self, *, use_cached: bool = False) -> bytes:
        """Download the attachment from the URL Fluxer issued for it.

        A signed URL with less than an hour left is refreshed first when the
        attachment has a client attached.

        Args:
            use_cached: Download from `proxy_url` (the Media Proxy copy) instead
                of `url`.

        Returns:
            The attachment bytes.

        Raises:
            ValueError: The attachment has no URL.
            HTTPException: Refreshing an expiring URL failed.
            aiohttp.ClientError: The download fails or returns an HTTP error.
        """
        expires_at = self.url_expires_at
        if (
            self._http is not None
            and expires_at is not None
            and expires_at - datetime.now(timezone.utc) < _REFRESH_MARGIN
        ):
            await self.refresh()
        return await _download(self._download_url(use_cached))

    async def save(
        self,
        fp: str | os.PathLike[str] | IO[bytes],
        *,
        seek_begin: bool = True,
        use_cached: bool = False,
    ) -> int:
        """Download the attachment into a file.

        Args:
            fp: The destination path (created or overwritten), or a binary file
                object.
            seek_begin: For a file object, rewind it to the start after writing.
            use_cached: Download from `proxy_url` instead of `url`.

        Returns:
            The number of bytes written.

        Raises:
            ValueError: The attachment has no URL.
            HTTPException: Refreshing an expiring URL failed.
            aiohttp.ClientError: The download fails or returns an HTTP error.
        """
        return _write(await self.read(use_cached=use_cached), fp, seek_begin)

    async def to_file(
        self,
        *,
        filename: str | None = None,
        spoiler: bool | None = None,
        description: str | None = None,
        use_cached: bool = False,
    ) -> File:
        """Download the attachment as a `File` ready to send again.

        Args:
            filename: The filename to send it with. Defaults to this
                attachment's filename.
            spoiler: Whether to send it as a spoiler. Defaults to whether this
                attachment is one.
            description: The alt text to send it with. Defaults to this
                attachment's description.
            use_cached: Download from `proxy_url` instead of `url`.

        Returns:
            A file holding the downloaded bytes.

        Raises:
            ValueError: The attachment has no URL.
            HTTPException: Refreshing an expiring URL failed.
            aiohttp.ClientError: The download fails or returns an HTTP error.
        """
        data = await self.read(use_cached=use_cached)
        return File(
            data,
            filename=filename or self.filename or _url_filename(self.url or ""),
            spoiler=self.is_spoiler() if spoiler is None else spoiler,
            description=self.description if description is None else description,
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert the attachment back to its payload form.

        Returns:
            A dict with the payload field names; optional fields that are `None`
            are left out.
        """
        data: dict[str, Any] = {
            "id": str(self.id),
            "filename": self.filename,
            "size": self.size,
            "url": self.url,
        }
        if self.proxy_url is not None:
            data["proxy_url"] = self.proxy_url
        if self.width is not None:
            data["width"] = self.width
        if self.height is not None:
            data["height"] = self.height
        if self.content_type is not None:
            data["content_type"] = self.content_type
        if self.description is not None:
            data["description"] = self.description

        for key in (
            "title",
            "content_hash",
            "placeholder",
            "flags",
            "nsfw",
            "duration",
            "waveform",
            "expires_at",
            "expired",
        ):
            value = int(self.flags) if key == "flags" else getattr(self, key)
            if value is not None:
                data[key] = value
        return data


__all__ = ("Attachment",)
