"""Dataclasses for Fluxer response payloads that have no richer model.

Covers attachment upload plans, message search results, saved messages, account
data (relationships, sessions, settings, connections) and guild responses such as
bans, vanity URLs, discovery and bulk expression results.
"""

from __future__ import annotations

from ._model_factory import _snapshot

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, TypeAlias, TypeVar

if TYPE_CHECKING:
    from .models import Channel, Message, User
    from .http import HTTPClient


SearchScope: TypeAlias = Literal[
    "current",
    "open_dms",
    "all_dms",
    "all_guilds",
    "all",
    "open_dms_and_all_guilds",
]
SearchAuthorType: TypeAlias = Literal["user", "bot", "webhook"]
SearchContentType: TypeAlias = Literal[
    "image", "sound", "video", "file", "sticker", "embed", "link", "poll", "snapshot"
]
SearchEmbedType: TypeAlias = Literal["image", "video", "sound", "article"]
SearchSortBy: TypeAlias = Literal["timestamp", "relevance"]
SearchSortOrder: TypeAlias = Literal["asc", "desc"]


def _maybe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _unwrap(data: dict[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        value = data.get(key)
        if isinstance(value, dict):
            return value
    return data


@dataclass(slots=True)
class AttachmentUploadSpec:
    """One file to plan in a presigned attachment upload request.

    Attributes:
        id: The client-chosen attachment index the response refers back to.
        filename: The filename shown to recipients.
        file_size: The exact file size in bytes.
        content_type: The MIME type of the file, such as `image/png`.
    """

    id: int
    filename: str
    file_size: int
    content_type: str

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AttachmentUploadSpec:
        """Build an `AttachmentUploadSpec` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `AttachmentUploadSpec`.
        """
        return cls(
            id=int(data["id"]),
            filename=data["filename"],
            file_size=int(data["file_size"]),
            content_type=data["content_type"],
        )

    def to_dict(self) -> dict[str, Any]:
        """Return this specification as a request payload item.

        Returns:
            A dict with `id`, `filename`, `file_size` and `content_type`.
        """
        return {
            "id": self.id,
            "filename": self.filename,
            "file_size": self.file_size,
            "content_type": self.content_type,
        }


@dataclass(slots=True)
class AttachmentUploadPart:
    """One part of a multipart presigned attachment upload.

    Attributes:
        part_number: The one-based index of this part.
        upload_url: The signed URL to `PUT` this part's bytes to. Send it without an
            `Authorization` header.
    """

    part_number: int
    upload_url: str

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AttachmentUploadPart:
        """Build an `AttachmentUploadPart` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `AttachmentUploadPart`.
        """
        return cls(part_number=int(data["part_number"]), upload_url=data["upload_url"])


@dataclass(slots=True)
class AttachmentUpload:
    """Presigned upload details for one message attachment.

    After uploading the bytes, pass `to_attachment_payload()` in the message's
    `attachments` list so the message claims the upload.

    Attributes:
        id: The attachment index from the matching `AttachmentUploadSpec`.
        filename: The filename shown to recipients.
        upload_filename: The opaque upload key the message payload uses to claim the
            uploaded file.
        file_size: The declared file size in bytes.
        content_type: The MIME type of the file.
        upload_mode: How to upload the bytes: `"singlepart"` or `"multipart"`.
        upload_url: The signed URL to `PUT` the whole file to, for a singlepart
            upload. `None` for a multipart upload.
        upload_id: The multipart upload ID to send when completing the upload.
            `None` for a singlepart upload.
        part_size: The size in bytes of every part except the last. `None` for a
            singlepart upload.
        parts: The signed part destinations, in ascending part order. Empty for a
            singlepart upload.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: int
    filename: str
    upload_filename: str
    file_size: int
    content_type: str
    upload_mode: str
    upload_url: str | None = None
    upload_id: str | None = None
    part_size: int | None = None
    parts: list[AttachmentUploadPart] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AttachmentUpload:
        """Build an `AttachmentUpload` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `AttachmentUpload`.
        """
        return cls(
            id=int(data["id"]),
            filename=data["filename"],
            upload_filename=data["upload_filename"],
            file_size=int(data["file_size"]),
            content_type=data["content_type"],
            upload_mode=data["upload_mode"],
            upload_url=data.get("upload_url"),
            upload_id=data.get("upload_id"),
            part_size=_maybe_int(data.get("part_size")),
            parts=[
                AttachmentUploadPart.from_data(part) for part in data.get("parts", [])
            ],
            raw_data=data,
        )

    @property
    def is_multipart(self) -> bool:
        """Whether this upload must be sent in parts and then completed."""
        return self.upload_mode == "multipart"

    def to_attachment_payload(
        self, *, description: str | None = None
    ) -> dict[str, Any]:
        """Return the message `attachments` item that claims this upload.

        Args:
            description: The attachment's alt text, or `None` to leave it out.

        Returns:
            A dict with `id`, `filename`, `upload_filename` and, when given,
            `description`.
        """
        payload: dict[str, Any] = {
            "id": self.id,
            "filename": self.filename,
            "upload_filename": self.upload_filename,
        }
        if description is not None:
            payload["description"] = description
        return payload


@dataclass(slots=True)
class AttachmentUploadPlan:
    """The response to a presigned message attachment upload request.

    Attributes:
        attachments: The upload details, one per requested file.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    attachments: list[AttachmentUpload] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AttachmentUploadPlan:
        """Build an `AttachmentUploadPlan` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `AttachmentUploadPlan`.
        """
        return cls(
            attachments=[
                AttachmentUpload.from_data(item) for item in data.get("attachments", [])
            ],
            raw_data=data,
        )


@dataclass(slots=True)
class CompletedAttachmentUpload:
    """A finished multipart attachment upload.

    Attributes:
        upload_filename: The upload key to claim in a message `attachments` item.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    upload_filename: str
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> CompletedAttachmentUpload:
        """Build a `CompletedAttachmentUpload` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `CompletedAttachmentUpload`.
        """
        return cls(upload_filename=data["upload_filename"], raw_data=data)


@dataclass(slots=True)
class CompletedAttachmentUploadList:
    """The response to completing multipart attachment uploads.

    Attributes:
        uploads: The uploads that were completed.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    uploads: list[CompletedAttachmentUpload] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> CompletedAttachmentUploadList:
        """Build a `CompletedAttachmentUploadList` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `CompletedAttachmentUploadList`.
        """
        return cls(
            uploads=[
                CompletedAttachmentUpload.from_data(item)
                for item in data.get("uploads", [])
            ],
            raw_data=data,
        )


@dataclass(slots=True)
class SavedMessage:
    """A message the current user saved for later.

    Holds private data of the current user's account.

    Attributes:
        id: The ID of the saved entry.
        message_id: The ID of the saved message.
        channel_id: The ID of the channel the message is in.
        guild_id: The ID of the guild the message is in, or `None` for a DM.
        status: Whether the message is still available, as reported by Fluxer.
        saved_at: When the message was saved. Current responses don't include it,
            so this is usually `None`.
        message: The message as the current user can see it now, or `None` when it
            is no longer available.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: int | None = None
    message_id: int | None = None
    channel_id: int | None = None
    guild_id: int | None = None
    status: str | None = None
    saved_at: str | None = None
    message: Message | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> SavedMessage:
        """Build a `SavedMessage` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `SavedMessage`.
        """
        payload = _unwrap(data, "saved_message", "entry")
        message_data = payload.get("message")
        message = None
        if isinstance(message_data, dict):
            # Circular import: fluxer.models imports this module (via models.channel).
            from .models import Message  # noqa: PLC0415

            message = _snapshot(Message.from_data, message_data, http)
        return cls(
            id=_maybe_int(payload.get("id")),
            message_id=_maybe_int(
                payload.get("message_id") or (message_data or {}).get("id")
            ),
            channel_id=_maybe_int(
                payload.get("channel_id") or (message_data or {}).get("channel_id")
            ),
            guild_id=_maybe_int(
                payload.get("guild_id") or (message_data or {}).get("guild_id")
            ),
            status=payload.get("status"),
            saved_at=payload.get("saved_at"),
            message=message,
            raw_data=data,
        )


@dataclass(slots=True)
class ScheduledMessage:
    """A container for scheduled-message payloads.

    fluxer.py has no scheduled-message methods; this only holds data you parse
    yourself.

    Attributes:
        id: The ID of the scheduled message.
        channel_id: The ID of the target channel.
        scheduled_at: When the message is due to be sent, as an ISO 8601 string.
        scheduled_local_at: The scheduled time in the author's local time zone.
        timezone: The IANA time zone name the local time refers to.
        status: The scheduling status.
        status_reason: Why the message has its current status, if given.
        payload: The message body that will be sent.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: str
    channel_id: int | None = None
    scheduled_at: str | None = None
    scheduled_local_at: str | None = None
    timezone: str | None = None
    status: str | None = None
    status_reason: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> ScheduledMessage:
        """Build a `ScheduledMessage` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `ScheduledMessage`.
        """
        payload = _unwrap(data, "scheduled_message")
        return cls(
            id=str(payload.get("id") or payload.get("scheduled_message_id")),
            channel_id=_maybe_int(payload.get("channel_id")),
            scheduled_at=payload.get("scheduled_at"),
            scheduled_local_at=payload.get("scheduled_local_at"),
            timezone=payload.get("timezone"),
            status=payload.get("status"),
            status_reason=payload.get("status_reason"),
            payload=payload.get("message") or payload.get("payload") or {},
            raw_data=data,
        )


@dataclass(slots=True)
class Mention:
    """A recent mention of the current user.

    Holds private data of the current user's account.

    Attributes:
        message: The message that mentioned the user, or `None` when the payload
            didn't include a full message.
        message_id: The ID of that message.
        channel_id: The ID of the channel the message is in.
        guild_id: The ID of the guild the message is in, or `None` for a DM.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    message: Message | None = None
    message_id: int | None = None
    channel_id: int | None = None
    guild_id: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> Mention:
        """Build a `Mention` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `Mention`.
        """
        payload = _unwrap(data, "mention", "message")
        message = None
        if "content" in payload and "author" in payload:
            # Circular import: fluxer.models imports this module (via models.channel).
            from .models import Message  # noqa: PLC0415

            message = _snapshot(Message.from_data, payload, http)
        return cls(
            message=message,
            message_id=_maybe_int(payload.get("id") or payload.get("message_id")),
            channel_id=_maybe_int(payload.get("channel_id")),
            guild_id=_maybe_int(payload.get("guild_id")),
            raw_data=data,
        )


@dataclass(slots=True)
class Relationship:
    """A friendship, block or pending friend request of the current user.

    Only user tokens can call the relationship routes; bot tokens get 403.

    Attributes:
        id: The ID of the related account.
        user_id: The ID of the related account, read from `user_id` or the nested
            user object.
        type: The relationship type: `1` friend, `2` blocked, `3` incoming friend
            request, `4` outgoing friend request.
        nickname: The private nickname the current user gave this account, or
            `None`.
        since: When the relationship reached its current type, as an ISO 8601
            string.
        user: The related account.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        share_voice_activity: Whether the current user shares voice activity with
            this friend.
        friend_shares_voice_activity: Whether this friend shares voice activity with
            the current user. Always `True` for non-friend types.
    """

    id: int | None = None
    user_id: int | None = None
    type: str | int | None = None
    nickname: str | None = None
    since: str | None = None
    user: User | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    share_voice_activity: bool | None = None
    friend_shares_voice_activity: bool | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> Relationship:
        """Build a `Relationship` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `Relationship`.
        """
        payload = _unwrap(data, "relationship")
        user_data = payload.get("user")
        user = None
        if isinstance(user_data, dict):
            # Circular import: fluxer.models imports this module (via models.channel).
            from .models import User  # noqa: PLC0415

            user = _snapshot(User.from_data, user_data, http)
        return cls(
            id=_maybe_int(payload.get("id")),
            user_id=_maybe_int(payload.get("user_id") or (user_data or {}).get("id")),
            type=payload.get("type"),
            nickname=payload.get("nickname"),
            since=payload.get("since") or payload.get("created_at"),
            user=user,
            share_voice_activity=payload.get("share_voice_activity"),
            friend_shares_voice_activity=payload.get("friend_shares_voice_activity"),
            raw_data=data,
        )


@dataclass(slots=True)
class FavoriteMeme:
    """A meme in the current user's saved media.

    Holds private data of the current user's account.

    Attributes:
        id: The ID of the meme.
        owner_id: The ID of the owning account.
        name: The display name of the meme, 1 to 100 characters.
        tags: The search tags, each 1 to 30 characters.
        url: The CDN URL of the stored copy.
        filename: The filename of the stored copy.
        content_type: The MIME type of the stored copy.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        user_id: The ID of the owning account.
        alt_text: The alt text, or `None` when none is set.
        attachment_id: The ID of the attachment that stores the copy.
        content_hash: The content hash used for deduplication, or `None`.
        size: The stored size in bytes.
        width: The width in pixels, or `None` when unknown or not applicable.
        height: The height in pixels, or `None` when unknown or not applicable.
        duration: The duration in seconds, or `None` when unknown or not applicable.
        is_gifv: Whether the media is a video converted from a GIF.
        gif_slug: The GIF provider's slug this meme came from, or `None`.
        gif_provider: The name of the provider that issued `gif_slug`, or `None`.
        media: The provider's format map for a GIF-sourced meme, or `None`.
        placeholder: The thumbhash placeholder recorded when saving, or `None`.
    """

    id: str
    owner_id: int | None = None
    name: str | None = None
    tags: list[str] = field(default_factory=list)
    url: str | None = None
    filename: str | None = None
    content_type: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    user_id: int | None = None
    alt_text: str | None = None
    attachment_id: int | None = None
    content_hash: str | None = None
    size: int | None = None
    width: int | None = None
    height: int | None = None
    duration: float | None = None
    is_gifv: bool | None = None
    gif_slug: str | None = None
    gif_provider: str | None = None
    media: dict[str, Any] | None = None
    placeholder: str | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> FavoriteMeme:
        """Build a `FavoriteMeme` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `FavoriteMeme`.
        """
        payload = _unwrap(data, "meme", "favorite_meme")
        return cls(
            id=str(payload.get("id") or payload.get("meme_id")),
            owner_id=_maybe_int(payload.get("owner_id") or payload.get("user_id")),
            name=payload.get("name"),
            tags=list(payload.get("tags") or []),
            url=payload.get("url"),
            filename=payload.get("filename"),
            content_type=payload.get("content_type"),
            user_id=int(payload["user_id"])
            if payload.get("user_id") is not None
            else None,
            alt_text=payload.get("alt_text"),
            attachment_id=int(payload["attachment_id"])
            if payload.get("attachment_id") is not None
            else None,
            content_hash=payload.get("content_hash"),
            size=payload.get("size"),
            width=payload.get("width"),
            height=payload.get("height"),
            duration=payload.get("duration"),
            is_gifv=payload.get("is_gifv"),
            gif_slug=payload.get("gif_slug"),
            gif_provider=payload.get("gif_provider"),
            media=payload.get("media"),
            placeholder=payload.get("placeholder"),
            raw_data=data,
        )


@dataclass(slots=True)
class SearchResult:
    """One page of message search results.

    Returned by the message search methods once the search index is ready; see
    `SearchIndexing` for the other case.

    Attributes:
        messages: The matching messages, in the order Fluxer returned them.
        channels: The channels the matching messages are in.
        total: The total number of matches across all pages.
        hits_per_page: The page size used for this search.
        page: The page number of this result, starting at 1.
        cursor: The `cursor` value from the response, if any. Fluxer paginates by
            `page`, not by this value.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    messages: list[Message] = field(default_factory=list)
    channels: list[Channel] = field(default_factory=list)
    total: int = 0
    hits_per_page: int = 25
    page: int = 1
    cursor: list[str] | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def next_cursor(self) -> list[str] | None:
        """The response's `cursor` value; an alias of `cursor`.

        Fluxer doesn't accept this for pagination. Request the next `page` instead.
        """
        return self.cursor

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> SearchResult:
        """Build a `SearchResult` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `SearchResult`.
        """
        # Circular import: fluxer.models imports this module (via models.channel).
        from .models import Channel, Message  # noqa: PLC0415

        raw_messages = data.get("messages", data.get("results", []))
        raw_channels = data.get("channels") or []
        channels = [
            _snapshot(Channel.from_data, item, http)
            for item in raw_channels
            if isinstance(item, dict)
        ]
        channels_by_id = {channel.id: channel for channel in channels}
        messages = [
            _snapshot(Message.from_data, item.get("message", item), http)
            for item in raw_messages
            if isinstance(item, dict)
        ]
        for message in messages:
            message._channel = channels_by_id.get(message.channel_id)

        total = data.get("total")
        if total is None:
            total = data.get("total_results", 0)
        cursor = data.get("cursor")
        return cls(
            messages=messages,
            channels=channels,
            total=_maybe_int(total) or 0,
            hits_per_page=_maybe_int(data.get("hits_per_page")) or 25,
            page=_maybe_int(data.get("page")) or 1,
            cursor=[str(item) for item in cursor] if isinstance(cursor, list) else None,
            raw_data=data,
        )


@dataclass(slots=True)
class SearchIndexing:
    """A search response saying Fluxer is still building the search index.

    Retry the search later.

    Attributes:
        indexing: Always `True`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    indexing: Literal[True] = True
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> SearchIndexing:
        """Build a `SearchIndexing` from a decoded API payload.

        Args:
            data: The decoded JSON payload.

        Returns:
            The parsed `SearchIndexing`.
        """
        return cls(raw_data=data)


SearchResponse: TypeAlias = SearchResult | SearchIndexing


def parse_search_response(
    data: dict[str, Any], http: HTTPClient | None = None
) -> SearchResponse:
    """Parse a message search response into the matching result type.

    Args:
        data: The decoded search response.
        http: The HTTP client bound to the returned messages and channels, if any.

    Returns:
        A `SearchIndexing` when the body has `"indexing": true`, otherwise a
        `SearchResult`.
    """
    if data.get("indexing") is True:
        return SearchIndexing.from_data(data)
    return SearchResult.from_data(data, http)


@dataclass(slots=True)
class ReadState:
    """The current user's read state for one channel.

    Holds private data of the current user's account.

    Attributes:
        channel_id: The ID of the channel.
        mention_count: The number of unread mentions in the channel.
        last_message_id: The ID of the last message read, or `None` when nothing is
            recorded.
        last_pin_timestamp: When pins were last acknowledged, as an ISO 8601 string,
            or `None` if never.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        id: The ID of the channel; same as `channel_id`.
        version: The read-state version as a decimal string, used to order updates.
    """

    channel_id: int | None = None
    mention_count: int | None = None
    last_message_id: int | None = None
    last_pin_timestamp: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    id: int | None = None
    version: str | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> ReadState:
        """Build a `ReadState` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `ReadState`.
        """
        payload = _unwrap(data, "read_state")
        return cls(
            channel_id=_maybe_int(payload.get("id") or payload.get("channel_id")),
            mention_count=_maybe_int(payload.get("mention_count")),
            last_message_id=_maybe_int(payload.get("last_message_id")),
            last_pin_timestamp=payload.get("last_pin_timestamp"),
            id=_maybe_int(payload.get("id")),
            version=payload.get("version"),
            raw_data=data,
        )


@dataclass(slots=True)
class FavoriteGif:
    """A GIF from the current user's favorites, resolved through the media proxy.

    Holds private data of the current user's account.

    Attributes:
        url: The source URL of the GIF.
        proxy_url: The media proxy URL of the preview format.
        media: The available formats, keyed by format name.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        width: The width of the preview format in pixels.
        height: The height of the preview format in pixels.
        content_type: The MIME type of the media at `proxy_url`.
        placeholder: The thumbhash placeholder.
    """

    url: str | None = None
    proxy_url: str | None = None
    media: dict[str, Any] = field(default_factory=dict)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    width: int | None = None
    height: int | None = None
    content_type: str | None = None
    placeholder: str | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> FavoriteGif:
        """Build a `FavoriteGif` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `FavoriteGif`.
        """
        payload = _unwrap(data, "gif", "entry")
        return cls(
            url=payload.get("url") or payload.get("source_url"),
            proxy_url=payload.get("proxy_url") or payload.get("media_proxy_url"),
            media=payload.get("media") or {},
            width=payload.get("width"),
            height=payload.get("height"),
            content_type=payload.get("content_type"),
            placeholder=payload.get("placeholder"),
            raw_data=data,
        )


@dataclass(slots=True)
class GiftCode:
    """A premium gift code.

    Holds private data of the current user's account.

    Attributes:
        code: The gift code to redeem.
        duration_type: The unit `duration_quantity` is counted in.
        duration_quantity: How many `duration_type` units the gift grants.
        redeemed: Whether the code has been redeemed. Inferred from `redeemed_at`
            when the payload doesn't say.
        created_at: When the code was created, as an ISO 8601 string.
        redeemed_at: When the code was redeemed, or `None` if it hasn't been.
        created_by: The user who created the code.
        redeemed_by: The user who redeemed the code, or `None`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    code: str
    duration_type: str | None = None
    duration_quantity: int | None = None
    redeemed: bool | None = None
    created_at: str | None = None
    redeemed_at: str | None = None
    created_by: User | None = None
    redeemed_by: User | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> GiftCode:
        """Build a `GiftCode` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `GiftCode`.
        """
        payload = _unwrap(data, "gift", "gift_code")
        # Circular import: fluxer.models imports this module (via models.channel).
        from .models import User  # noqa: PLC0415

        created_by_data = payload.get("created_by")
        redeemed_by_data = payload.get("redeemed_by")
        return cls(
            code=payload["code"],
            duration_type=payload.get("duration_type"),
            duration_quantity=_maybe_int(payload.get("duration_quantity")),
            redeemed=payload.get("redeemed")
            if payload.get("redeemed") is not None
            else payload.get("redeemed_at") is not None,
            created_at=payload.get("created_at"),
            redeemed_at=payload.get("redeemed_at"),
            created_by=_snapshot(User.from_data, created_by_data, http)
            if isinstance(created_by_data, dict)
            else None,
            redeemed_by=_snapshot(User.from_data, redeemed_by_data, http)
            if isinstance(redeemed_by_data, dict)
            else None,
            raw_data=data,
        )


@dataclass(slots=True)
class PackSummary:
    """A container for expression-pack metadata.

    fluxer.py has no pack methods; this only holds data you parse yourself.

    Attributes:
        id: The ID of the pack.
        name: The name of the pack. Empty when the payload has none.
        description: The pack description, or `None`.
        type: The pack type, such as emoji or sticker.
        creator_id: The ID of the user who created the pack.
        created_at: When the pack was created, as an ISO 8601 string.
        updated_at: When the pack was last updated, as an ISO 8601 string.
        installed_at: When the current user installed the pack, or `None`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: int
    name: str
    description: str | None = None
    type: str | None = None
    creator_id: int | None = None
    created_at: str | None = None
    updated_at: str | None = None
    installed_at: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> PackSummary:
        """Build a `PackSummary` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `PackSummary`.
        """
        payload = _unwrap(data, "pack")
        return cls(
            id=int(payload["id"]),
            name=payload.get("name", ""),
            description=payload.get("description"),
            type=payload.get("type"),
            creator_id=_maybe_int(payload.get("creator_id")),
            created_at=payload.get("created_at"),
            updated_at=payload.get("updated_at"),
            installed_at=payload.get("installed_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class PackDashboardSection:
    """One section (emoji or sticker) of a pack dashboard.

    fluxer.py has no pack methods; this only holds data you parse yourself.

    Attributes:
        installed_limit: How many packs of this kind can be installed.
        created_limit: How many packs of this kind can be created.
        installed: The installed packs.
        created: The packs the user created.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    installed_limit: int | None = None
    created_limit: int | None = None
    installed: list[PackSummary] = field(default_factory=list)
    created: list[PackSummary] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> PackDashboardSection:
        """Build a `PackDashboardSection` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `PackDashboardSection`.
        """
        payload = _unwrap(data, "section")
        return cls(
            installed_limit=_maybe_int(payload.get("installed_limit")),
            created_limit=_maybe_int(payload.get("created_limit")),
            installed=[
                PackSummary.from_data(item, http)
                for item in payload.get("installed", [])
                if isinstance(item, dict)
            ],
            created=[
                PackSummary.from_data(item, http)
                for item in payload.get("created", [])
                if isinstance(item, dict)
            ],
            raw_data=data,
        )


@dataclass(slots=True)
class PackDashboard:
    """A container for pack dashboard metadata.

    fluxer.py has no pack methods; this only holds data you parse yourself.

    Attributes:
        emoji: The emoji pack section.
        sticker: The sticker pack section.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    emoji: PackDashboardSection
    sticker: PackDashboardSection
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> PackDashboard:
        """Build a `PackDashboard` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `PackDashboard`.
        """
        payload = _unwrap(data, "dashboard", "packs")
        return cls(
            emoji=PackDashboardSection.from_data(payload.get("emoji", {}), http),
            sticker=PackDashboardSection.from_data(payload.get("sticker", {}), http),
            raw_data=data,
        )


@dataclass(slots=True)
class EntranceSound:
    """A clip in the current user's entrance sound library.

    Holds private data of the current user's account.

    Attributes:
        id: The ID of the sound.
        name: The display label, 1 to 32 characters.
        hash: The 16-character hex digest of the stored audio.
        extension: The stored file extension: `mp3`, `ogg`, `m4a` or `wav`.
        content_type: The MIME type the clip is served with.
        duration_ms: The duration in milliseconds, at most 5200.
        size_bytes: The size in bytes, at most 1048576.
        url: The CDN URL of the clip.
        created_at: When the clip was uploaded, as an ISO 8601 string.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: int
    name: str
    hash: str | None = None
    extension: str | None = None
    content_type: str | None = None
    duration_ms: int | None = None
    size_bytes: int | None = None
    url: str | None = None
    created_at: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> EntranceSound:
        """Build an `EntranceSound` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `EntranceSound`.
        """
        payload = _unwrap(data, "sound", "entrance_sound")
        return cls(
            id=int(payload["id"]),
            name=payload.get("name", ""),
            hash=payload.get("hash"),
            extension=payload.get("extension"),
            content_type=payload.get("content_type"),
            duration_ms=_maybe_int(payload.get("duration_ms")),
            size_bytes=_maybe_int(payload.get("size_bytes")),
            url=payload.get("url"),
            created_at=payload.get("created_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class EntranceSoundSelection:
    """The entrance sound chosen for one scope.

    Attributes:
        scope_id: The scope the selection applies to.
        sound_id: The ID of the chosen sound.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    scope_id: str
    sound_id: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> EntranceSoundSelection:
        """Build an `EntranceSoundSelection` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `EntranceSoundSelection`.
        """
        payload = _unwrap(data, "selection")
        return cls(
            scope_id=payload.get("scope_id", ""),
            sound_id=_maybe_int(payload.get("sound_id")),
            raw_data=data,
        )


@dataclass(slots=True)
class EntranceSoundLibrary:
    """The current user's entrance sounds and the scopes they are selected for.

    Holds private data of the current user's account.

    Attributes:
        sounds: The clips the user owns.
        selections: The sound chosen for each scope. Scopes with no choice are left
            out.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    sounds: list[EntranceSound] = field(default_factory=list)
    selections: list[EntranceSoundSelection] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> EntranceSoundLibrary:
        """Build an `EntranceSoundLibrary` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `EntranceSoundLibrary`.
        """
        payload = _unwrap(data, "library", "entrance_sounds")
        return cls(
            sounds=[
                EntranceSound.from_data(item, http)
                for item in payload.get("sounds", [])
                if isinstance(item, dict)
            ],
            selections=[
                EntranceSoundSelection.from_data(item, http)
                for item in payload.get("selections", [])
                if isinstance(item, dict)
            ],
            raw_data=data,
        )


@dataclass(slots=True)
class Theme:
    """The response to creating a custom theme.

    Holds private data of the current user's account.

    Attributes:
        id: The ID of the created theme.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: str
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> Theme:
        """Build a `Theme` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `Theme`.
        """
        payload = _unwrap(data, "theme")
        return cls(id=str(payload["id"]), raw_data=data)


@dataclass(slots=True)
class BanEntry:
    """A ban in a guild.

    Attributes:
        user: The banned user.
        reason: The ban reason, or `None` when none was given.
        moderator_id: The ID of the moderator who issued or last replaced the ban.
        banned_at: When the ban was issued or last replaced, as an ISO 8601 string.
        expires_at: When a temporary ban ends, or `None` for a permanent ban.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    user: User
    reason: str | None = None
    moderator_id: int | None = None
    banned_at: str | None = None
    expires_at: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> BanEntry:
        """Build a `BanEntry` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `BanEntry`.
        """
        payload = _unwrap(data, "ban")
        # Circular import: fluxer.models imports this module (via models.channel).
        from .models import User  # noqa: PLC0415

        return cls(
            user=_snapshot(User.from_data, payload["user"], http),
            reason=payload.get("reason"),
            moderator_id=_maybe_int(payload.get("moderator_id")),
            banned_at=payload.get("banned_at"),
            expires_at=payload.get("expires_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class DiscoveryGuild:
    """A guild listed in Fluxer's discovery directory.

    Attributes:
        id: The ID of the guild.
        name: The guild name when it was indexed.
        description: The listing description, or `None`.
        member_count: The guild's member count.
        online_count: The number of online members.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        icon: The guild icon hash, or `None`.
        banner: The guild banner hash, or `None`.
        category_type: The discovery category of the listing.
        primary_language: The listing's primary language code, or `None`.
        custom_tags: The listing's custom tags.
        features: The guild's feature flags.
        verification_level: The guild's verification level.
    """

    id: int | None = None
    name: str | None = None
    description: str | None = None
    member_count: int | None = None
    online_count: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    icon: str | None = None
    banner: str | None = None
    category_type: int | None = None
    primary_language: str | None = None
    custom_tags: list[str] | None = None
    features: list[str] | None = None
    verification_level: int | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> DiscoveryGuild:
        """Build a `DiscoveryGuild` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `DiscoveryGuild`.
        """
        payload = _unwrap(data, "guild", "discovery_guild")
        return cls(
            id=_maybe_int(payload.get("id") or payload.get("guild_id")),
            name=payload.get("name"),
            description=payload.get("description"),
            member_count=_maybe_int(payload.get("member_count")),
            online_count=_maybe_int(payload.get("online_count")),
            icon=payload.get("icon"),
            banner=payload.get("banner"),
            category_type=payload.get("category_type"),
            primary_language=payload.get("primary_language"),
            custom_tags=payload.get("custom_tags"),
            features=payload.get("features"),
            verification_level=payload.get("verification_level"),
            raw_data=data,
        )


@dataclass(slots=True)
class VanityUrl:
    """A guild's vanity invite.

    Attributes:
        code: The vanity invite code, or `None` when the guild has none.
        uses: How many times the vanity invite has been used.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    code: str | None = None
    uses: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> VanityUrl:
        """Build a `VanityUrl` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `VanityUrl`.
        """
        payload = _unwrap(data, "vanity_url", "vanity")
        return cls(
            code=payload.get("code") or payload.get("vanity_url_code"),
            uses=_maybe_int(payload.get("uses")),
            raw_data=data,
        )


_BulkResult = TypeVar("_BulkResult", bound="BulkOperationResult")


@dataclass(slots=True)
class BulkOperationResult:
    """The result of a bulk create request.

    Attributes:
        items: The raw payloads of the items that were created.
        failed: The raw entries for the items that failed.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    items: list[Any] = field(default_factory=list)
    failed: list[Any] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls: type[_BulkResult], data: dict[str, Any], http: HTTPClient | None = None
    ) -> _BulkResult:
        """Build a `BulkOperationResult` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `BulkOperationResult`.
        """
        return cls(
            items=list(data.get("success", [])),
            failed=list(data.get("failed", [])),
            raw_data=data,
        )


@dataclass(slots=True)
class DiscoveryApplication:
    """A guild's application to be listed in discovery.

    Attributes:
        guild_id: The ID of the guild.
        status: The application status.
        category_id: The discovery category; the same value as `category_type`.
        category_type: The discovery category of the listing.
        description: The listing description.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        guild_nsfw_level: The guild's NSFW level.
        primary_language: The listing's primary language code, or `None`.
        custom_tags: The listing's custom tags, at most 10.
        applied_at: When the application was submitted, as an ISO 8601 string.
        reviewed_at: When it was approved or rejected, or `None`.
        review_reason: The reason given with the review, or `None`.
        removed_at: When an approved listing was removed, or `None`.
        removal_reason: The reason given for the removal, or `None`.
    """

    guild_id: int | None = None
    status: str | None = None
    category_id: str | int | None = None
    category_type: int | None = None
    description: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    guild_nsfw_level: int | None = None
    primary_language: str | None = None
    custom_tags: list[str] | None = None
    applied_at: str | None = None
    reviewed_at: str | None = None
    review_reason: str | None = None
    removed_at: str | None = None
    removal_reason: str | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> DiscoveryApplication:
        """Build a `DiscoveryApplication` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `DiscoveryApplication`.
        """
        payload = _unwrap(data, "application", "discovery_application")
        return cls(
            guild_id=_maybe_int(payload.get("guild_id")),
            status=payload.get("status"),
            category_id=payload.get("category_type"),
            category_type=payload.get("category_type"),
            description=payload.get("description"),
            guild_nsfw_level=payload.get("guild_nsfw_level"),
            primary_language=payload.get("primary_language"),
            custom_tags=payload.get("custom_tags"),
            applied_at=payload.get("applied_at"),
            reviewed_at=payload.get("reviewed_at"),
            review_reason=payload.get("review_reason"),
            removed_at=payload.get("removed_at"),
            removal_reason=payload.get("removal_reason"),
            raw_data=data,
        )


@dataclass(slots=True)
class DiscoveryStatus:
    """A guild's discovery eligibility and current application.

    Attributes:
        guild_id: The ID of the guild, when the payload includes it.
        status: The discovery status, when the payload includes it.
        eligible: Whether the guild meets the requirements to apply.
        application: The current application, or `None` when the guild has never
            applied or has withdrawn.
        min_member_count: The member count the instance requires for discovery.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    guild_id: int | None = None
    status: str | None = None
    eligible: bool | None = None
    application: DiscoveryApplication | None = None
    min_member_count: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> DiscoveryStatus:
        """Build a `DiscoveryStatus` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `DiscoveryStatus`.
        """
        payload = _unwrap(data, "discovery", "status")
        app_data = payload.get("application") or payload.get("discovery_application")
        return cls(
            guild_id=_maybe_int(payload.get("guild_id")),
            status=payload.get("status"),
            eligible=payload.get("eligible"),
            min_member_count=payload.get("min_member_count"),
            application=DiscoveryApplication.from_data(app_data, http)
            if isinstance(app_data, dict)
            else None,
            raw_data=data,
        )


@dataclass(slots=True)
class GuildTransferResult:
    """The response to transferring guild ownership.

    Attributes:
        guild_id: The ID of the guild.
        owner_id: The ID of the new owner.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    guild_id: int | None = None
    owner_id: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> GuildTransferResult:
        """Build a `GuildTransferResult` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `GuildTransferResult`.
        """
        payload = _unwrap(data, "guild")
        return cls(
            guild_id=_maybe_int(payload.get("id") or payload.get("guild_id")),
            owner_id=_maybe_int(payload.get("owner_id")),
            raw_data=data,
        )


class BulkEmojiResult(BulkOperationResult):
    """The result of bulk-creating guild emojis.

    Attributes:
        items: The raw payloads of the emojis that were created.
        failed: The raw entries for the emojis that failed.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """


class BulkStickerResult(BulkOperationResult):
    """The result of bulk-creating guild stickers.

    Attributes:
        items: The raw payloads of the stickers that were created.
        failed: The raw entries for the stickers that failed.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """


@dataclass(slots=True)
class Team:
    """A container for team metadata on an application.

    fluxer.py has no team methods; this only holds data from a payload.

    Attributes:
        id: The ID of the team.
        name: The team name.
        owner_user_id: The ID of the team owner.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: int | None = None
    name: str | None = None
    owner_user_id: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> Team:
        """Build a `Team` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `Team`.
        """
        return cls(
            id=_maybe_int(data.get("id")),
            name=data.get("name"),
            owner_user_id=_maybe_int(data.get("owner_user_id") or data.get("owner_id")),
            raw_data=data,
        )


@dataclass(slots=True)
class AppInfo:
    """A Fluxer OAuth2 application.

    Attributes:
        id: The ID of the application.
        name: The application name.
        redirect_uris: The registered OAuth2 redirect URIs.
        bot_public: Whether anyone can add the bot, not only the owner.
        bot_require_code_grant: Whether adding the bot requires the full OAuth2
            code grant.
        client_secret: The OAuth2 client secret, when the response includes it.
            Not shown in `repr()`; keep it secret.
        bot: The application's bot user, or `None`.
        team: The team that owns the application, or `None`.
        description: The application description, or `None`.
        icon: The application icon hash, or `None`.
        verify_key: The application's public verification key, or `None`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: int
    name: str
    redirect_uris: list[str] = field(default_factory=list)
    bot_public: bool = False
    bot_require_code_grant: bool = False
    client_secret: str | None = field(default=None, repr=False)
    bot: User | None = None
    _owner: User | None = field(default=None, repr=False)
    team: Team | None = None
    description: str | None = None
    icon: str | None = None
    verify_key: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> AppInfo:
        """Build an `AppInfo` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `AppInfo`.
        """
        payload = _unwrap(data, "application", "app")
        # Circular import: fluxer.models imports this module (via models.channel).
        from .models import User  # noqa: PLC0415

        bot_data = payload.get("bot")
        bot = None
        if isinstance(bot_data, dict):
            bot = _snapshot(User.from_data, bot_data, http)
        team_data = payload.get("team")
        return cls(
            id=int(payload["id"]),
            name=payload.get("name", ""),
            redirect_uris=list(payload.get("redirect_uris") or []),
            bot_public=bool(payload.get("bot_public", False)),
            bot_require_code_grant=bool(payload.get("bot_require_code_grant", False)),
            client_secret=payload.get("client_secret"),
            bot=bot,
            _owner=_snapshot(User.from_data, payload["owner"], http)
            if payload.get("owner") is not None
            else None,
            team=Team.from_data(team_data, http)
            if isinstance(team_data, dict)
            else None,
            description=payload.get("description"),
            icon=payload.get("icon"),
            verify_key=payload.get("verify_key"),
            raw_data=data,
        )

    @property
    def owner(self) -> User | None:
        """The user who owns the application, or `None` if the response omits it."""
        return self._owner


@dataclass(slots=True)
class AuthSession:
    """A login session on the current user's account.

    Holds private data of the current user's account.

    Attributes:
        id: The session identifier; same as `id_hash`.
        id_hash: The base64url SHA-256 hash of the session token.
        masked_ip: The partly redacted IP address of the session.
        client_info: The client metadata recorded when the session was created.
        approx_last_used_at: Roughly when the session was last used, as an ISO 8601
            string.
        current: Whether this is the session making the request.
        ip: The partly redacted IP address; same as `masked_ip`.
        user_agent: The user agent, when the payload includes it.
        created_at: When the session was created, when the payload includes it.
        last_used_at: Roughly when the session was last used; same as
            `approx_last_used_at`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: str | None = None
    id_hash: str | None = None
    masked_ip: str | None = None
    client_info: dict[str, Any] | None = None
    approx_last_used_at: str | None = None
    current: bool | None = None
    ip: str | None = None
    user_agent: str | None = None
    created_at: str | None = None
    last_used_at: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> AuthSession:
        """Build an `AuthSession` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `AuthSession`.
        """
        payload = _unwrap(data, "session", "auth_session")
        return cls(
            id=payload.get("id_hash"),
            id_hash=payload.get("id_hash"),
            masked_ip=payload.get("masked_ip"),
            client_info=payload.get("client_info"),
            approx_last_used_at=payload.get("approx_last_used_at"),
            current=payload.get("current"),
            ip=payload.get("masked_ip"),
            user_agent=payload.get("user_agent"),
            created_at=payload.get("created_at"),
            last_used_at=payload.get("approx_last_used_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class MFAState:
    """Which verification methods an account can use for sudo mode.

    Parsed from a sudo-mode-required error body. `has_mfa` comes from the top level
    of the body and is separate from the per-method flags; it stays `None` when the
    body doesn't include it.

    Attributes:
        totp: Whether an authenticator app code can be used.
        webauthn: Whether a WebAuthn security key or passkey can be used.
        backup_codes: Whether the account has an unused backup code.
        has_mfa: Whether the account has any authenticator enrolled.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    totp: bool | None = None
    webauthn: bool | None = None
    backup_codes: bool | None = None
    has_mfa: bool | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> MFAState:
        """Build a `MFAState` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `MFAState`.
        """
        payload = _unwrap(data, "mfa", "state")
        methods = payload.get("methods", payload)
        return cls(
            totp=methods.get("totp"),
            webauthn=methods.get("webauthn"),
            backup_codes=methods.get("backup_codes"),
            has_mfa=payload.get("has_mfa"),
            raw_data=data,
        )


@dataclass(slots=True)
class WebAuthnCredential:
    """A WebAuthn credential (security key or passkey) on the current user's account.

    Holds private data of the current user's account.

    Attributes:
        id: The base64url credential ID.
        name: The user-assigned name, 1 to 100 characters.
        created_at: When the credential was registered, as an ISO 8601 string.
        last_used_at: When it was last used to sign in, or `None`.
        rp_id: The domain the credential was created for.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    id: str | None = None
    name: str | None = None
    created_at: str | None = None
    last_used_at: str | None = None
    rp_id: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> WebAuthnCredential:
        """Build a `WebAuthnCredential` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `WebAuthnCredential`.
        """
        payload = _unwrap(data, "credential", "webauthn_credential")
        return cls(
            id=str(payload.get("id") or payload.get("credential_id") or ""),
            name=payload.get("name"),
            created_at=payload.get("created_at"),
            last_used_at=payload.get("last_used_at"),
            rp_id=payload.get("rp_id"),
            raw_data=data,
        )


@dataclass(slots=True)
class UserSettings:
    """The current user's client settings.

    Holds private data of the current user's account.

    Attributes:
        theme: The client theme.
        status: The presence status, such as `online` or `idle`.
        locale: The user's locale, such as `en-US`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        status_resets_at: When the scheduled status reset happens, or `None`.
        status_resets_to: The status the scheduled reset applies, or `None`.
        restricted_guilds: The IDs of guilds where DMs from members are blocked.
        bot_restricted_guilds: The IDs of guilds where DMs from bots are blocked.
        default_guilds_restricted: Whether newly joined guilds block DMs from
            members.
        bot_default_guilds_restricted: Whether newly joined guilds block DMs from
            bots.
        inline_attachment_media: Whether attachment media is shown inline.
        inline_embed_media: Whether embed media is shown inline.
        gif_auto_play: Whether GIFs play automatically.
        render_embeds: Whether message embeds are shown.
        render_reactions: Whether message reactions are shown.
        animate_emoji: Whether custom emojis animate.
        animate_stickers: The sticker animation setting.
        render_spoilers: The spoiler display setting.
        message_display_compact: Whether messages use compact display.
        friend_source_flags: Flags for who may send friend requests.
        incoming_call_flags: Flags for who may call the user.
        group_dm_add_permission_flags: Flags for who may add the user to group DMs.
        guild_folders: The guild sidebar layout.
        custom_status: The custom status, or `None` when none is set.
        afk_timeout: Idle seconds before the user is shown as away.
        time_format: The time format setting.
        developer_mode: Whether developer mode is on.
        trusted_domains: The link domains the user trusts.
        default_hide_muted_channels: Whether newly joined guilds hide muted
            channels.
        sensitive_content_friend_dm_filter: The sensitive media filter for DMs from
            friends.
        sensitive_content_non_friend_dm_filter: The sensitive media filter for DMs
            from non-friends.
        sensitive_content_guild_filter: The sensitive media filter for guilds.
        suppress_unprivileged_self_mentions: Whether direct and reply mentions from
            unprivileged users are suppressed.
        suppress_unprivileged_self_mentions_bypass_user_ids: The IDs of users exempt
            from that suppression.
        staff_dm_access_user_ids: The IDs of users granted staff DM access.
        synced_preferences: The base64-encoded synced preferences blob.
        profile_privacy: The profile privacy level.
        default_share_voice_activity: Whether new friendships start with voice
            activity sharing on.
    """

    theme: str | None = None
    status: str | None = None
    locale: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    status_resets_at: str | None = None
    status_resets_to: str | None = None
    restricted_guilds: list[int] = field(default_factory=list)
    bot_restricted_guilds: list[int] = field(default_factory=list)
    default_guilds_restricted: bool | None = None
    bot_default_guilds_restricted: bool | None = None
    inline_attachment_media: bool | None = None
    inline_embed_media: bool | None = None
    gif_auto_play: bool | None = None
    render_embeds: bool | None = None
    render_reactions: bool | None = None
    animate_emoji: bool | None = None
    animate_stickers: int | None = None
    render_spoilers: int | None = None
    message_display_compact: bool | None = None
    friend_source_flags: int | None = None
    incoming_call_flags: int | None = None
    group_dm_add_permission_flags: int | None = None
    guild_folders: list[dict[str, Any]] = field(default_factory=list)
    custom_status: dict[str, Any] | None = None
    afk_timeout: int | None = None
    time_format: int | None = None
    developer_mode: bool | None = None
    trusted_domains: list[str] = field(default_factory=list)
    default_hide_muted_channels: bool | None = None
    sensitive_content_friend_dm_filter: int | None = None
    sensitive_content_non_friend_dm_filter: int | None = None
    sensitive_content_guild_filter: int | None = None
    suppress_unprivileged_self_mentions: bool | None = None
    suppress_unprivileged_self_mentions_bypass_user_ids: list[int] = field(
        default_factory=list
    )
    staff_dm_access_user_ids: list[int] = field(default_factory=list)
    synced_preferences: str | None = None
    profile_privacy: int | None = None
    default_share_voice_activity: bool | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> UserSettings:
        """Build an `UserSettings` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `UserSettings`.
        """
        payload = _unwrap(data, "settings", "user_settings")
        return cls(
            theme=payload.get("theme"),
            status=payload.get("status"),
            locale=payload.get("locale"),
            status_resets_at=payload.get("status_resets_at"),
            status_resets_to=payload.get("status_resets_to"),
            restricted_guilds=[
                int(item) for item in payload.get("restricted_guilds", [])
            ],
            bot_restricted_guilds=[
                int(item) for item in payload.get("bot_restricted_guilds", [])
            ],
            default_guilds_restricted=payload.get("default_guilds_restricted"),
            bot_default_guilds_restricted=payload.get("bot_default_guilds_restricted"),
            inline_attachment_media=payload.get("inline_attachment_media"),
            inline_embed_media=payload.get("inline_embed_media"),
            gif_auto_play=payload.get("gif_auto_play"),
            render_embeds=payload.get("render_embeds"),
            render_reactions=payload.get("render_reactions"),
            animate_emoji=payload.get("animate_emoji"),
            animate_stickers=payload.get("animate_stickers"),
            render_spoilers=payload.get("render_spoilers"),
            message_display_compact=payload.get("message_display_compact"),
            friend_source_flags=payload.get("friend_source_flags"),
            incoming_call_flags=payload.get("incoming_call_flags"),
            group_dm_add_permission_flags=payload.get("group_dm_add_permission_flags"),
            guild_folders=list(payload.get("guild_folders", [])),
            custom_status=payload.get("custom_status"),
            afk_timeout=payload.get("afk_timeout"),
            time_format=payload.get("time_format"),
            developer_mode=payload.get("developer_mode"),
            trusted_domains=list(payload.get("trusted_domains", [])),
            default_hide_muted_channels=payload.get("default_hide_muted_channels"),
            sensitive_content_friend_dm_filter=payload.get(
                "sensitive_content_friend_dm_filter"
            ),
            sensitive_content_non_friend_dm_filter=payload.get(
                "sensitive_content_non_friend_dm_filter"
            ),
            sensitive_content_guild_filter=payload.get(
                "sensitive_content_guild_filter"
            ),
            suppress_unprivileged_self_mentions=payload.get(
                "suppress_unprivileged_self_mentions"
            ),
            suppress_unprivileged_self_mentions_bypass_user_ids=[
                int(item)
                for item in payload.get(
                    "suppress_unprivileged_self_mentions_bypass_user_ids", []
                )
            ],
            staff_dm_access_user_ids=[
                int(item) for item in payload.get("staff_dm_access_user_ids", [])
            ],
            synced_preferences=payload.get("synced_preferences"),
            profile_privacy=payload.get("profile_privacy"),
            default_share_voice_activity=payload.get("default_share_voice_activity"),
            raw_data=data,
        )


@dataclass(slots=True)
class UserConnection:
    """An external account linked to the current user.

    Holds private data of the current user's account.

    Attributes:
        id: The ID of the connection, unique within its type.
        type: The connection type, such as a domain or Bluesky.
        name: The domain or Bluesky handle shown for the connection.
        verified: Whether the latest ownership check passed.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        visibility_flags: Flags controlling who can see the connection.
        sort_order: The position in the user's connection list.
    """

    id: str | None = None
    type: str | None = None
    name: str | None = None
    verified: bool | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    visibility_flags: int | None = None
    sort_order: int | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> UserConnection:
        """Build an `UserConnection` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `UserConnection`.
        """
        payload = _unwrap(data, "connection")
        return cls(
            id=str(payload.get("id") or ""),
            type=payload.get("type"),
            name=payload.get("name"),
            verified=payload.get("verified"),
            visibility_flags=payload.get("visibility_flags"),
            sort_order=payload.get("sort_order"),
            raw_data=data,
        )


@dataclass(slots=True)
class AuthorizedIP:
    """A container for authorized-IP metadata.

    Fluxer documents no response with these fields and fluxer.py has no method that
    returns this. Missing values stay `None`.

    Attributes:
        ip: The IP address.
        location: The approximate location of the IP address.
        authorized_at: When the IP address was authorized.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    ip: str | None = None
    location: str | None = None
    authorized_at: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> AuthorizedIP:
        """Build an `AuthorizedIP` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `AuthorizedIP`.
        """
        payload = _unwrap(data, "ip", "authorized_ip")
        return cls(
            ip=payload.get("ip") or payload.get("ip_address"),
            location=payload.get("location"),
            authorized_at=payload.get("authorized_at") or payload.get("created_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class DataHarvest:
    """A data export (harvest) of the current user's account.

    Holds private data of the current user's account.

    Attributes:
        id: The harvest ID as a string, or `None`.
        status: The harvest status.
        download_url: The temporary archive download URL, or `None` before the
            archive is ready.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        harvest_id: The harvest ID.
        created_at: When the export was requested, as an ISO 8601 string.
        started_at: When the current attempt started, or `None` while pending.
        completed_at: When the archive was written, or `None`.
        failed_at: When the latest attempt failed, or `None`.
        file_size: The archive size in bytes as a decimal string, or `None`.
        progress_percent: Progress from 0 to 100.
        progress_step: The current processing step.
        error_message: Why the latest attempt failed, or `None`.
        download_url_expires_at: When the download link stops working, or `None`.
        expires_at: Seven days after this response was produced.
    """

    id: str | None = None
    status: str | None = None
    download_url: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    harvest_id: int | None = None
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    failed_at: str | None = None
    file_size: str | None = None
    progress_percent: float | None = None
    progress_step: str | None = None
    error_message: str | None = None
    download_url_expires_at: str | None = None
    expires_at: str | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> DataHarvest:
        """Build a `DataHarvest` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `DataHarvest`.
        """
        payload = _unwrap(data, "harvest", "data_harvest", "export")
        return cls(
            id=str(payload["harvest_id"])
            if payload.get("harvest_id") is not None
            else None,
            status=payload.get("status"),
            download_url=payload.get("download_url") or payload.get("url"),
            harvest_id=_maybe_int(payload.get("harvest_id")),
            created_at=payload.get("created_at"),
            started_at=payload.get("started_at"),
            completed_at=payload.get("completed_at"),
            failed_at=payload.get("failed_at"),
            file_size=payload.get("file_size"),
            progress_percent=payload.get("progress_percent"),
            progress_step=payload.get("progress_step"),
            error_message=payload.get("error_message"),
            download_url_expires_at=payload.get("download_url_expires_at"),
            expires_at=payload.get("expires_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class CallEligibility:
    """Whether the current user can start or ring a call in a private channel.

    Attributes:
        channel_id: The ID of the channel, when the payload includes it.
        can_call: Whether a call can be started, when the payload includes it.
        ringable: Whether the current user can ring the other recipients.
        active: Whether a call is already active, when the payload includes it.
        silent: Whether a new call notifies the recipient without ringing.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    channel_id: int | None = None
    can_call: bool | None = None
    ringable: bool | None = None
    active: bool | None = None
    silent: bool | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> CallEligibility:
        """Build a `CallEligibility` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `CallEligibility`.
        """
        payload = _unwrap(data, "eligibility", "call")
        return cls(
            channel_id=_maybe_int(payload.get("channel_id")),
            can_call=payload.get("can_call")
            if "can_call" in payload
            else payload.get("eligible"),
            ringable=payload.get("ringable"),
            active=payload.get("active", payload.get("has_active_call")),
            silent=payload.get("silent", payload.get("silent_mode")),
            raw_data=data,
        )


@dataclass(slots=True)
class RTCRegion:
    """A voice (RTC) region.

    Attributes:
        id: The ID of the region.
        name: The display name of the region.
        optimal: Whether this is the closest region, when the payload includes it.
        deprecated: Whether the region is deprecated, when the payload includes it.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        emoji: The emoji shown for the region.
    """

    id: str | None = None
    name: str | None = None
    optimal: bool | None = None
    deprecated: bool | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    emoji: str | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> RTCRegion:
        """Build a `RTCRegion` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `RTCRegion`.
        """
        payload = _unwrap(data, "region", "rtc_region")
        return cls(
            id=payload.get("id"),
            name=payload.get("name"),
            optimal=payload.get("optimal"),
            deprecated=payload.get("deprecated"),
            emoji=payload.get("emoji"),
            raw_data=data,
        )


@dataclass(slots=True)
class CallState:
    """A private-channel call, from a Call Create or Call Update event.

    Attributes:
        channel_id: The ID of the channel the call is in.
        region: The voice region of the call.
        active: Not sent by Fluxer; `None` unless the payload includes it.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        message_id: The ID of the call message.
        ringing: The IDs of the recipients being rung.
        voice_states: The participants' raw voice states.
        recipients: The IDs of all channel recipients, or `None` when the payload
            doesn't include them.
        created_at: When the call started, in Unix milliseconds, or `None`.
    """

    channel_id: int | None = None
    region: str | None = None
    active: bool | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    message_id: int | None = None
    ringing: list[int] = field(default_factory=list)
    voice_states: list[dict[str, Any]] = field(default_factory=list)
    recipients: list[int] | None = None
    created_at: int | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> CallState:
        """Build a `CallState` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `CallState`.
        """
        payload = _unwrap(data, "call", "state")
        return cls(
            channel_id=_maybe_int(payload.get("channel_id")),
            region=payload.get("region") or payload.get("rtc_region"),
            active=payload.get("active"),
            message_id=_maybe_int(payload.get("message_id")),
            ringing=[int(item) for item in payload.get("ringing", [])],
            voice_states=list(payload.get("voice_states", [])),
            recipients=[int(item) for item in payload["recipients"]]
            if "recipients" in payload
            else None,
            created_at=payload.get("created_at"),
            raw_data=data,
        )


@dataclass(slots=True)
class VoiceDebugSession:
    """A container for voice debug metadata.

    Fluxer documents no response with these fields and fluxer.py has no method that
    returns this. Missing values stay `None`.

    Attributes:
        channel_id: The ID of the voice channel.
        enabled: Whether debugging is on.
        session_id: The ID of the debug session.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
    """

    channel_id: int | None = None
    enabled: bool | None = None
    session_id: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> VoiceDebugSession:
        """Build a `VoiceDebugSession` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `VoiceDebugSession`.
        """
        payload = _unwrap(data, "session", "voice_debug_session")
        return cls(
            channel_id=_maybe_int(payload.get("channel_id")),
            enabled=payload.get("enabled")
            if "enabled" in payload
            else payload.get("active"),
            session_id=payload.get("session_id") or payload.get("id"),
            raw_data=data,
        )


@dataclass(slots=True)
class SlowmodeState:
    """The current user's slowmode state in a channel.

    Attributes:
        channel_id: The ID of the channel, when the payload includes it.
        interval: The slowmode interval in seconds; same as `rate_limit_per_user`.
        next_allowed_at: When the user can send next; same as
            `next_send_allowed_at`.
        raw_data: The raw payload this object was built from. Not shown in `repr()`.
        rate_limit_per_user: The slowmode interval in seconds, or `0` when slowmode
            is off.
        retry_after_ms: Milliseconds until the user can send again, or `0`.
        next_send_allowed_at: When the user can send next, or `None` when they can
            send now.
        can_bypass: Whether the user has the permission to bypass slowmode.
    """

    channel_id: int | None = None
    interval: int | None = None
    next_allowed_at: str | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    rate_limit_per_user: int | None = None
    retry_after_ms: int | None = None
    next_send_allowed_at: str | None = None
    can_bypass: bool | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> SlowmodeState:
        """Build a `SlowmodeState` from a decoded API payload.

        Args:
            data: The decoded JSON payload.
            http: The HTTP client bound to nested models, if any.

        Returns:
            The parsed `SlowmodeState`.
        """
        payload = _unwrap(data, "slowmode", "state")
        return cls(
            channel_id=_maybe_int(payload.get("channel_id")),
            interval=_maybe_int(
                payload.get("interval", payload.get("rate_limit_per_user"))
            ),
            next_allowed_at=payload.get("next_send_allowed_at"),
            rate_limit_per_user=payload.get("rate_limit_per_user"),
            retry_after_ms=payload.get("retry_after_ms"),
            next_send_allowed_at=payload.get("next_send_allowed_at"),
            can_bypass=payload.get("can_bypass"),
            raw_data=data,
        )


__all__ = (
    "AttachmentUploadSpec",
    "AttachmentUploadPart",
    "AttachmentUpload",
    "AttachmentUploadPlan",
    "CompletedAttachmentUpload",
    "CompletedAttachmentUploadList",
    "SavedMessage",
    "ScheduledMessage",
    "Mention",
    "Relationship",
    "FavoriteMeme",
    "SearchResult",
    "SearchIndexing",
    "parse_search_response",
    "ReadState",
    "FavoriteGif",
    "GiftCode",
    "PackSummary",
    "PackDashboardSection",
    "PackDashboard",
    "EntranceSound",
    "EntranceSoundSelection",
    "EntranceSoundLibrary",
    "Theme",
    "BanEntry",
    "DiscoveryGuild",
    "VanityUrl",
    "BulkOperationResult",
    "DiscoveryApplication",
    "DiscoveryStatus",
    "GuildTransferResult",
    "BulkEmojiResult",
    "BulkStickerResult",
    "Team",
    "AppInfo",
    "AuthSession",
    "MFAState",
    "WebAuthnCredential",
    "UserSettings",
    "UserConnection",
    "AuthorizedIP",
    "DataHarvest",
    "CallEligibility",
    "RTCRegion",
    "CallState",
    "VoiceDebugSession",
    "SlowmodeState",
    "SearchScope",
    "SearchAuthorType",
    "SearchContentType",
    "SearchEmbedType",
    "SearchSortBy",
    "SearchSortOrder",
    "SearchResponse",
)
