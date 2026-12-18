"""The `Message` and `PartialMessage` models, plus message references and snapshots."""

from __future__ import annotations

from .._model_factory import _snapshot

from .._endpoints import asset_url

from .._types import UNSET, UnsetType
from ..enums import MessageReferenceType, MessageType
from ..flags import MessageFlags
from ..sticker import Sticker
from .attachment import Attachment
from .embed import Embed
from .member import GuildMember
from .reaction import PartialEmoji, Reaction
from .thread import ThreadArchiveDuration
from .user import User

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Union

from ..utils import process_embed_args

from ..utils import snowflake_to_datetime

if TYPE_CHECKING:
    from ..state import ConnectionState
    from ..file import File
    from ..mentions import AllowedMentions
    from ..http import HTTPClient
    from .channel import Channel
    from .guild import Guild


@dataclass(slots=True)
class ChannelMention:
    """A channel that a message's content links by ID.

    Attributes:
        id: The channel's ID.
        name: The channel's name, or an empty string if the payload had none.
        type: The channel type as a raw integer.
        guild_id: The ID of the guild the channel belongs to, or `None` when the
            payload doesn't include it.
    """

    id: int
    name: str = ""
    type: int = 0
    guild_id: int | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> ChannelMention:
        """Build a channel mention from a channel mention payload.

        Args:
            data: The channel mention payload.

        Returns:
            The parsed channel mention.
        """
        return cls(
            id=int(data["id"]),
            name=data.get("name") or "",
            type=data.get("type", 0),
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
        )


@dataclass(slots=True)
class MessageCall:
    """The call details attached to a call message in a private channel.

    Attributes:
        participants: The IDs of the users who joined the call.
        ended_timestamp: When the call ended, as the ISO 8601 string Fluxer
            sent, or `None` while it is ongoing.
    """

    participants: list[int] = field(default_factory=list)
    ended_timestamp: str | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> MessageCall:
        """Build the call details from a message call payload.

        Args:
            data: The message call payload.

        Returns:
            The parsed call details.
        """
        return cls(
            participants=[int(item) for item in data.get("participants", [])],
            ended_timestamp=data.get("ended_timestamp"),
        )


def _message_type(value: Any) -> MessageType | int:
    try:
        return MessageType(value)
    except ValueError:
        return int(value)


def _reference_type(value: Any) -> MessageReferenceType | int:
    try:
        return MessageReferenceType(value)
    except ValueError:
        return int(value)


@dataclass(slots=True)
class MessageReference:
    """A reference to another message: a reply, a forward or a published copy's source.

    Build one with `from_message()` or `Message.to_reference()` and pass it as
    `reference=` to `send()`. Received messages expose theirs as
    `Message.reference`.

    Attributes:
        message_id: The referenced message's ID, or `None` for a
            ``CHANNEL_FOLLOW_ADD`` system message, which references a channel
            only.
        channel_id: The referenced message's channel ID. Required when
            forwarding.
        guild_id: The referenced message's guild ID, or `None` in a private
            channel.
        type: A `MessageReferenceType`, an unknown integer from a newer Fluxer,
            or `None` when unset (Fluxer treats that as `default`, a reply).
        attachment_ids: For a forward, the IDs of the attachments to copy (at
            most 10). `None` copies every attachment.
        embed_indices: For a forward, the indices of the embeds to copy (at most
            10). `None` copies every embed.
    """

    message_id: int | None
    channel_id: int | None = None
    guild_id: int | None = None
    type: MessageReferenceType | int | None = None
    attachment_ids: list[int] | None = None
    embed_indices: list[int] | None = None
    _resolved: Message | DeletedReferencedMessage | None = field(
        default=None, init=False, repr=False, compare=False
    )
    _http: HTTPClient | None = field(
        default=None, init=False, repr=False, compare=False
    )

    @property
    def resolved(self) -> Message | DeletedReferencedMessage | None:
        """The referenced message, if Fluxer included it.

        A `DeletedReferencedMessage` when the referenced message was deleted, and
        `None` when the payload didn't include it or the reference was built
        locally.
        """
        return self._resolved

    @property
    def jump_url(self) -> str:
        """A link to the referenced message in the web app.

        Private channels use ``@me`` in place of the guild ID.
        """
        guild_id = self.guild_id if self.guild_id is not None else "@me"
        path = f"channels/{guild_id}/{self.channel_id}"
        if self.message_id is not None:
            path = f"{path}/{self.message_id}"
        return asset_url(self._http, "webapp", path)

    def _bind_resolved(self, value: Message | DeletedReferencedMessage | None) -> None:
        """Set the resolved value from the message that owns this reference."""
        self._resolved = value

    @classmethod
    def from_message(
        cls,
        message: Message | PartialMessage,
        *,
        type: MessageReferenceType = MessageReferenceType.default,
        attachment_ids: list[int] | None = None,
        embed_indices: list[int] | None = None,
    ) -> MessageReference:
        """Create a reference to an existing message.

        Args:
            message: The message to reference.
            type: The kind of reference. `MessageReferenceType.forward` makes the
                send a forward; the default makes it a reply.
            attachment_ids: For a forward, the IDs of the attachments to copy
                (at most 10). `None` copies every attachment.
            embed_indices: For a forward, the indices of the embeds to copy (at
                most 10). `None` copies every embed.

        Returns:
            A reference to the message.
        """
        self = cls(
            message_id=message.id,
            channel_id=message.channel_id,
            guild_id=_message_guild_id(message),
            type=type,
            attachment_ids=attachment_ids,
            embed_indices=embed_indices,
        )
        self._http = message._http
        return self

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> MessageReference:
        """Build a reference from a message reference payload.

        Args:
            data: The message reference payload.

        Returns:
            The parsed reference.
        """
        raw_type = data.get("type")
        return cls(
            message_id=int(data["message_id"]) if data.get("message_id") else None,
            channel_id=int(data["channel_id"]) if data.get("channel_id") else None,
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
            type=_reference_type(raw_type) if raw_type is not None else None,
            attachment_ids=[int(item) for item in data["attachment_ids"]]
            if "attachment_ids" in data
            else None,
            embed_indices=[int(item) for item in data["embed_indices"]]
            if "embed_indices" in data
            else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert the reference to a message reference payload for sending.

        Returns:
            A dict with the fields that are set; IDs become strings and `None`
            fields are left out.
        """
        data: dict[str, Any] = {}
        if self.message_id is not None:
            data["message_id"] = str(self.message_id)
        if self.channel_id is not None:
            data["channel_id"] = str(self.channel_id)
        if self.guild_id is not None:
            data["guild_id"] = str(self.guild_id)
        if self.type is not None:
            data["type"] = int(self.type)
        if self.attachment_ids is not None:
            data["attachment_ids"] = [str(item) for item in self.attachment_ids]
        if self.embed_indices is not None:
            data["embed_indices"] = list(self.embed_indices)
        return data


def _message_guild_id(message: Message | PartialMessage) -> int | None:
    if isinstance(message, Message):
        return message.guild_id
    return message._guild.id if message._guild is not None else None


ReferenceLike = Union["Message", "PartialMessage", MessageReference, "dict[str, Any]"]


def _reference_payload(reference: ReferenceLike) -> dict[str, Any]:
    """Turn a ``reference=`` argument into a message reference input object."""
    if isinstance(reference, dict):
        return reference
    if isinstance(reference, MessageReference):
        return reference.to_dict()
    if isinstance(reference, (Message, PartialMessage)):
        return reference.to_message_reference_dict()
    raise TypeError(
        "reference must be a Message, PartialMessage, MessageReference or dict, "
        f"not {type(reference).__name__}"
    )


def _merge_reference(reference: ReferenceLike | None, kwargs: dict[str, Any]) -> None:
    """Move ``reference`` into ``kwargs["message_reference"]`` for send_message."""
    if reference is None:
        return
    if kwargs.get("message_reference") is not None:
        raise TypeError("pass either reference or message_reference, not both")
    kwargs["message_reference"] = _reference_payload(reference)


def _forward_reference(
    message: Message | PartialMessage,
    attachments: Sequence[Attachment | int] | None,
    embed_indices: Sequence[int] | None,
) -> MessageReference:
    return MessageReference.from_message(
        message,
        type=MessageReferenceType.forward,
        attachment_ids=[
            item.id if isinstance(item, Attachment) else int(item)
            for item in attachments
        ]
        if attachments is not None
        else None,
        embed_indices=list(embed_indices) if embed_indices is not None else None,
    )


@dataclass(slots=True)
class CrosspostSourceGuild:
    """The public profile of the guild a published copy came from.

    Returned by `Message.fetch_crosspost_source()`. You don't need to be a
    member of the guild.

    Attributes:
        id: The guild ID.
        name: The guild name.
        icon_hash: The guild icon hash, or `None`.
        banner_hash: The guild banner hash, or `None`.
        description: The discovery description, or `None` outside discovery.
        features: ``VERIFIED``, ``PARTNERED`` and ``DISCOVERABLE`` when set.
        badge_ids: IDs of the guild's custom badges.
        approximate_member_count: About how many members the guild has, or
            `None` if not sent.
        approximate_presence_count: About how many members are online, or `None`
            if not sent.
        discoverable: Whether the guild can be joined through discovery.
    """

    id: int
    name: str
    icon_hash: str | None = None
    banner_hash: str | None = None
    description: str | None = None
    features: list[str] = field(default_factory=list)
    badge_ids: list[int] = field(default_factory=list)
    approximate_member_count: int | None = None
    approximate_presence_count: int | None = None
    discoverable: bool = False

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> CrosspostSourceGuild:
        """Build the source guild from a crosspost source guild object.

        Args:
            data: The ``guild`` of a crosspost source object.

        Returns:
            The parsed guild profile.
        """
        return cls(
            id=int(data["id"]),
            name=data["name"],
            icon_hash=data.get("icon"),
            banner_hash=data.get("banner"),
            description=data.get("description"),
            features=list(data.get("features", [])),
            badge_ids=[int(item) for item in data.get("badge_ids", [])],
            approximate_member_count=data.get("approximate_member_count"),
            approximate_presence_count=data.get("approximate_presence_count"),
            discoverable=bool(data.get("discoverable", False)),
        )


@dataclass(slots=True)
class DeletedReferencedMessage:
    """Stands in for a referenced message that was deleted.

    You get this from `MessageReference.resolved` or
    `Message.referenced_message`.

    Attributes:
        id: The deleted message's ID, or `None` if unknown.
        channel_id: The ID of the channel it was in, or `None` if unknown.
        guild_id: The ID of the guild it was in, or `None` in a private channel
            or if unknown.
    """

    id: int | None = None
    channel_id: int | None = None
    guild_id: int | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> DeletedReferencedMessage:
        """Build the placeholder from the IDs of the deleted message.

        Args:
            data: A payload with the message's `id`, `channel_id` and `guild_id`.

        Returns:
            The placeholder.
        """
        return cls(
            id=int(data["id"]) if data.get("id") else None,
            channel_id=int(data["channel_id"]) if data.get("channel_id") else None,
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
        )


@dataclass(slots=True)
class MessageSnapshot:
    """A copy of a forwarded message, as it was when it was forwarded.

    You get these from `Message.message_snapshots` on a forward.

    Attributes:
        timestamp: When the original message was created, as the ISO 8601
            string Fluxer sent.
        content: The original message's text, or an empty string if it had
            none.
        edited_timestamp: When the original message was last edited, as an ISO
            8601 string, or `None` if it wasn't edited.
        type: The original message's type: a `MessageType`, or a raw integer for
            a type this version doesn't know.
        flags: The original message's flags, including any unnamed bits.
        mentions: The IDs of the users the original message mentioned.
        mention_roles: The IDs of the roles the original message mentioned.
        mention_channels: The channels the original content links by ID.
        embeds: The copied embeds.
        attachments: The copied attachments.
        stickers: The original message's stickers.
        raw_data: The snapshot payload, kept for fields this model doesn't
            parse. Hidden from `repr()`.
    """

    timestamp: str
    content: str = ""
    edited_timestamp: str | None = None
    type: MessageType | int = 0
    flags: MessageFlags = field(default_factory=MessageFlags)
    mentions: list[int] = field(default_factory=list)
    mention_roles: list[int] = field(default_factory=list)
    mention_channels: list[ChannelMention] = field(default_factory=list)
    embeds: list[Embed] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    stickers: list[Sticker] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        """Normalize an integer flag mask supplied to the constructor."""
        self.flags = MessageFlags(self.flags)

    @property
    def created_at(self) -> datetime:
        """When the original message was created, as an aware datetime."""
        return datetime.fromisoformat(self.timestamp.replace("Z", "+00:00"))

    @property
    def edited_at(self) -> datetime | None:
        """When the original message was last edited, or `None` if it wasn't."""
        if self.edited_timestamp is None:
            return None
        return datetime.fromisoformat(self.edited_timestamp.replace("Z", "+00:00"))

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> MessageSnapshot:
        """Build a snapshot from a message snapshot payload.

        Args:
            data: The snapshot payload; it must contain `timestamp`.
            http: The HTTP client to bind to the parsed attachments and stickers.

        Returns:
            The parsed snapshot.
        """
        return cls(
            timestamp=data["timestamp"],
            content=data.get("content", ""),
            edited_timestamp=data.get("edited_timestamp"),
            type=_message_type(data.get("type", 0)),
            flags=MessageFlags(data.get("flags", 0)),
            mentions=[int(item) for item in data.get("mentions", [])],
            mention_roles=[int(item) for item in data.get("mention_roles", [])],
            mention_channels=[
                ChannelMention.from_data(item)
                for item in data.get("mention_channels", [])
            ],
            embeds=[Embed.from_dict(item) for item in data.get("embeds", [])],
            attachments=[
                Attachment.from_data(item, http) for item in data.get("attachments", [])
            ],
            stickers=[
                Sticker.from_data(item, http) for item in data.get("stickers", [])
            ],
            raw_data=dict(data),
        )


def _bind_thread(
    data: dict[str, Any], http: HTTPClient | None, guild: Guild | None
) -> Channel:
    # Circular import: channel.py imports this module for Message.
    from .channel import Channel  # noqa: PLC0415

    thread = _snapshot(Channel.from_data, data, http)
    if guild is not None:
        thread._guild = guild
        if thread.guild_id is None:
            thread.guild_id = guild.id
    return thread


async def _start_thread(
    http: HTTPClient | None,
    channel_id: int,
    message_id: int,
    guild: Guild | None,
    *,
    name: str,
    auto_archive_duration: int | UnsetType,
    slowmode_delay: int | None,
    reason: str | None,
) -> Channel:
    if http is None:
        raise RuntimeError("Message is not bound to an HTTP client")
    data = await http.start_thread_with_message(
        channel_id,
        message_id,
        name=name,
        auto_archive_duration=auto_archive_duration,
        rate_limit_per_user=UNSET if slowmode_delay is None else slowmode_delay,
        reason=reason,
    )
    return _bind_thread(data, http, guild)


async def _fetch_thread(
    http: HTTPClient | None, message_id: int, guild: Guild | None
) -> Channel:
    if http is None:
        raise RuntimeError("Message is not bound to an HTTP client")
    return _bind_thread(await http.get_channel(message_id), http, guild)


@dataclass(slots=True)
class PartialMessage:
    """A message known only by its channel and ID.

    Use it to act on a message without fetching it first: edit, delete, react,
    pin, reply or forward. Get one from `Channel.get_partial_message()`; call
    `fetch()` for the full `Message`.

    Attributes:
        channel_id: The ID of the channel the message is in.
        id: The message's ID.
    """

    channel_id: int
    id: int
    _http: HTTPClient | None = field(default=None, repr=False)
    _channel: Channel | None = field(default=None, repr=False)
    _guild: Guild | None = field(default=None, repr=False)

    @property
    def jump_url(self) -> str:
        """A link to the message in the web app.

        Private channels use ``@me`` in place of the guild ID.
        """
        guild_id = self._guild.id if self._guild is not None else "@me"
        return asset_url(
            self._http, "webapp", f"channels/{guild_id}/{self.channel_id}/{self.id}"
        )

    async def fetch(self) -> Message:
        """Fetch the full message.

        Returns:
            The message.

        Raises:
            RuntimeError: The partial message has no HTTP client.
            NotFound: The message doesn't exist or is older than your history
                cutoff.
            Forbidden: You can't read messages in the channel.
            HTTPException: Fetching the message failed.
        """
        if self._http is None:
            raise RuntimeError("PartialMessage is not bound to an HTTP client")
        data = await self._http.get_message(self.channel_id, self.id)
        message = _snapshot(Message.from_data, data, self._http)
        message._channel = self._channel
        message._cache_guild(self._guild)
        return message

    async def edit(
        self, content: str | None | UnsetType = UNSET, **kwargs: Any
    ) -> Message:
        """Edit the message.

        Fields you leave out stay the same. The author can change anything;
        someone else with `MANAGE_MESSAGES` can only change the `SUPPRESS_EMBEDS`
        flag and the title and alt text of existing attachments.

        Args:
            content: The new text. Leave it out to keep the current text; pass
                `None` to clear it.
            **kwargs: Other fields to change: `embed` or `embeds` (an `Embed`,
                list of `Embed`s or payload dicts; an empty list removes them),
                `allowed_mentions`, `flags` and `attachments` (the attachments to
                keep).

        Returns:
            The edited message.

        Raises:
            RuntimeError: The partial message has no HTTP client.
            Forbidden: You can't edit this message.
            NotFound: The message doesn't exist.
            HTTPException: Editing the message failed.

        Note:
            The author of a published announcement message can edit it 3 times
            in a row, then once every 20 minutes.
        """
        if self._http is None:
            raise RuntimeError("PartialMessage is not bound to an HTTP client")
        kwargs = process_embed_args(kwargs)
        data = await self._http.edit_message(
            self.channel_id,
            self.id,
            content=content,
            **kwargs,
        )
        message = _snapshot(Message.from_data, data, self._http)
        message._channel = self._channel
        message._cache_guild(self._guild)
        return message

    async def delete(self) -> None:
        """Delete the message.

        You can always delete your own messages; deleting someone else's in a
        guild needs `MANAGE_MESSAGES`.

        Raises:
            RuntimeError: The partial message has no HTTP client.
            Forbidden: You can't delete this message.
            NotFound: The message doesn't exist.
            HTTPException: Deleting the message failed.

        Note:
            Only `DEFAULT`, `REPLY`, `CHANNEL_PINNED_MESSAGE`, `USER_JOIN`,
            `CHANNEL_FOLLOW_ADD` and `THREAD_CREATED` messages can be deleted.
        """
        if self._http is None:
            raise RuntimeError("PartialMessage is not bound to an HTTP client")
        await self._http.delete_message(self.channel_id, self.id)

    async def pin(self) -> None:
        """Pin the message to its channel.

        In a guild this needs `PIN_MESSAGES`. Only `DEFAULT` and `REPLY` messages
        can be pinned, and Fluxer posts a `CHANNEL_PINNED_MESSAGE` system message.

        Raises:
            RuntimeError: The partial message has no HTTP client.
            Forbidden: You don't have permission to pin messages.
            NotFound: The message doesn't exist.
            HTTPException: Pinning the message failed.
        """
        if self._http is None:
            raise RuntimeError("PartialMessage is not bound to an HTTP client")
        await self._http.pin_message(self.channel_id, self.id)

    async def unpin(self) -> None:
        """Unpin the message from its channel.

        In a guild this needs `PIN_MESSAGES`.

        Raises:
            RuntimeError: The partial message has no HTTP client.
            Forbidden: You don't have permission to unpin messages.
            NotFound: The message doesn't exist or isn't pinned.
            HTTPException: Unpinning the message failed.
        """
        if self._http is None:
            raise RuntimeError("PartialMessage is not bound to an HTTP client")
        await self._http.unpin_message(self.channel_id, self.id)

    async def ack(self) -> None:
        """Mark the channel as read up to this message.

        Raises:
            RuntimeError: The partial message has no HTTP client.
            HTTPException: Acknowledging the message failed.

        Note:
            Bot accounts can't use this; Fluxer only allows it for user accounts.
        """
        if self._http is None:
            raise RuntimeError("PartialMessage is not bound to an HTTP client")
        if hasattr(self._http, "ack_message"):
            await self._http.ack_message(self.channel_id, self.id)
        else:
            await self._http.acknowledge_message(self.channel_id, self.id)

    async def publish(self) -> None:
        """Publish this announcement channel message to every following channel.

        Fluxer copies the message into each following channel through its
        follower webhook. You need `SEND_MESSAGES`, plus `MANAGE_MESSAGES` to
        publish someone else's message.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to publish the message.
            NotFound: The message doesn't exist.
            HTTPException: Publishing failed, for example because the message
                was already published.

        Note:
            A message can be published once, and only a `default` message that
            isn't a reply, forward or copy. Each channel can publish 10 messages
            in a row, then one every 6 minutes.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.crosspost_message(self.channel_id, self.id)

    async def fetch_crosspost_source(self) -> CrosspostSourceGuild:
        """Fetch the guild a published copy came from.

        Works on a copy (``flags.is_crossposted``) and on a
        ``channel_follow_add`` system message. You don't need to be a member of
        the source guild.

        Returns:
            The public profile of the source guild.

        Raises:
            RuntimeError: The message has no HTTP client.
            NotFound: The message doesn't exist or isn't a published copy.
            HTTPException: Fetching the source failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        data = await self._http.get_crosspost_source(self.channel_id, self.id)
        return CrosspostSourceGuild.from_data(data["guild"])

    def to_reference(
        self, *, type: MessageReferenceType = MessageReferenceType.default
    ) -> MessageReference:
        """Create a `MessageReference` to this message.

        Pass the result as `reference=` to `send()` to reply to this message.

        Args:
            type: The kind of reference. `MessageReferenceType.forward` makes the
                send a forward; the default makes it a reply.

        Returns:
            The reference to this message.
        """
        return MessageReference.from_message(self, type=type)

    def to_message_reference_dict(self) -> dict[str, Any]:
        """Build the message reference payload for replying to this message.

        Returns:
            A dict with `message_id`, `channel_id` and, in a guild, `guild_id`,
            each as a string.
        """
        data: dict[str, Any] = {
            "message_id": str(self.id),
            "channel_id": str(self.channel_id),
        }
        guild_id = _message_guild_id(self)
        if guild_id is not None:
            data["guild_id"] = str(guild_id)
        return data

    async def forward(
        self,
        destination: Any,
        *,
        attachments: Sequence[Attachment | int] | None = None,
        embed_indices: Sequence[int] | None = None,
    ) -> Message:
        """Forward this message to a channel, user, member or command context.

        Fluxer copies the message into `message_snapshots` on the new message;
        the copy doesn't change when this message is edited or deleted.
        Forwards can't be edited afterwards.

        Args:
            destination: Anything with a `send(reference=...)` method, such as a
                `Channel`, `User`, `GuildMember` or `commands.Context`.
            attachments: The attachments (or attachment IDs) to copy, at most
                10. By default every attachment is copied.
            embed_indices: The indices into `embeds` to copy, at most 10. By
                default every embed is copied.

        Returns:
            The forward message sent to the destination.

        Raises:
            HTTPException: Forwarding failed, for example because you can't read
                this message or send in the destination.
        """
        reference = _forward_reference(self, attachments, embed_indices)
        return await destination.send(reference=reference)

    @property
    def thread(self) -> Channel | None:
        """The cached thread started from this message.

        `None` when there is no such thread, it isn't cached, or the guild isn't
        known.
        """
        return self._guild.get_thread(self.id) if self._guild is not None else None

    async def create_thread(
        self,
        *,
        name: str,
        auto_archive_duration: ThreadArchiveDuration | UnsetType = UNSET,
        slowmode_delay: int | None = None,
        reason: str | None = None,
    ) -> Channel:
        """Start a public thread from this message.

        Needs `CREATE_PUBLIC_THREADS` and `READ_MESSAGE_HISTORY`. Works on
        regular messages and replies in guild text and announcement channels.

        Args:
            name: The thread name, 1 to 100 characters.
            auto_archive_duration: Minutes of inactivity before the thread is
                archived. Fluxer defaults to 4320 (3 days).
            slowmode_delay: The thread's slowmode in seconds. Defaults to the
                channel's.
            reason: The reason shown in the guild's audit log.

        Returns:
            The created thread, whose ID is this message's ID.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to start threads.
            HTTPException: Starting the thread failed.
        """
        return await _start_thread(
            self._http,
            self.channel_id,
            self.id,
            self._guild,
            name=name,
            auto_archive_duration=auto_archive_duration,
            slowmode_delay=slowmode_delay,
            reason=reason,
        )

    async def fetch_thread(self) -> Channel:
        """Fetch the thread started from this message.

        Returns:
            The thread.

        Raises:
            RuntimeError: The message has no HTTP client.
            NotFound: No thread was started from this message.
            Forbidden: You can't see the thread.
            HTTPException: Fetching the thread failed.
        """
        return await _fetch_thread(self._http, self.id, self._guild)


@dataclass(slots=True)
class Message:
    """A message in a channel.

    You get these from events such as `on_message`, from `Channel.fetch_message()`
    and `Channel.history()`, and as the return value of `send()`; don't create
    them yourself.

    Attributes:
        id: The message's ID.
        channel_id: The ID of the channel the message is in.
        content: The message text, or an empty string when the message has only
            embeds, attachments or stickers.
        author: Who sent the message: a `GuildMember` when the payload includes
            one or the member is cached, otherwise a `User`. Always a `User` in
            private channels and for webhook messages.
        timestamp: When the message was created, as the ISO 8601 string Fluxer
            sent. Use `created_at` for a datetime.
        edited_timestamp: When the message was last edited, as an ISO 8601
            string, or `None` if it was never edited.
        embeds: The message's embeds, including link previews Fluxer built.
        attachments: The files attached to the message.
        member: The author as a `GuildMember`, from the payload or the member
            cache, or `None` outside guilds or when unknown.
        mentions: The users the message mentions.
        pinned: Whether the message is pinned.
        reactions: The reactions on the message, one `Reaction` per emoji.
        referenced_message: The message this one replies to or references: a
            `Message` (without its own `referenced_message`), a
            `DeletedReferencedMessage` if it was deleted, or `None`.
        message_reference: The raw reply, forward or copy reference, or `None`.
            `reference` gives the same object with `resolved` filled in.
        type: The message type: a `MessageType`, or a raw integer for a type
            this version doesn't know.
        flags: The message's flags, including any unnamed bits.
        mention_everyone: Whether the message mentions `@everyone`.
        tts: Whether the message was sent as text-to-speech.
        nonce: The nonce the sender attached, echoed back as a string of 1 to 32
            characters, or `None`.
        webhook_id: The ID of the webhook that sent the message, or `None` if a
            user sent it.
        call: The call details on a call message, or `None`.
        mention_roles: The IDs of the roles the message mentions.
        nsfw_emojis: The IDs of the custom emojis in the message that are marked
            as explicit.
        mention_channels: The channels the message content links by ID.
        message_snapshots: For a forward, the copies of the forwarded message.
        stickers: The stickers sent with the message.
        users: Users referenced in the content, embeds or snapshots without
            being mentioned (they aren't notified).
        channel_type: The type of the message's channel, as a raw integer.
            Only set on messages from the Message Create event.
        nicks: Group DM nicknames by user ID. Only set on messages from the
            Message Create event, when any nicknames are stored.
        mention_here: Whether the message mentions `@here`. Only set on
            messages from the Message Create event.
    """

    id: int
    channel_id: int
    content: str
    author: User | GuildMember
    timestamp: str
    edited_timestamp: str | None = None

    embeds: list[Embed] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    member: GuildMember | None = None
    mentions: list[User] = field(default_factory=list)
    pinned: bool = False
    reactions: list[Reaction] = field(default_factory=list)
    referenced_message: Message | DeletedReferencedMessage | None = None
    message_reference: MessageReference | None = None
    type: MessageType | int = 0
    flags: MessageFlags = field(default_factory=MessageFlags)
    mention_everyone: bool = False
    tts: bool = False
    nonce: str | None = None
    webhook_id: int | None = None
    call: MessageCall | None = None
    _guild_id: int | None = None
    mention_roles: list[int] = field(default_factory=list)
    nsfw_emojis: list[int] = field(default_factory=list)
    mention_channels: list[ChannelMention] = field(default_factory=list)
    message_snapshots: list[MessageSnapshot] = field(default_factory=list)
    stickers: list[Sticker] = field(default_factory=list)
    users: list[User] = field(default_factory=list)
    channel_type: int | None = None
    nicks: dict[int, str] = field(default_factory=dict)
    mention_here: bool = False

    _state: ConnectionState | None = field(default=None, repr=False, compare=False)
    _http: HTTPClient | None = field(default=None, repr=False)
    _channel: Channel | None = field(default=None, repr=False)
    _guild: Guild | None = field(default=None, repr=False)
    _member_from_cache: bool = field(default=False, repr=False, compare=False)
    _thread_data: dict[str, Any] | None = field(default=None, repr=False, compare=False)
    _thread: Channel | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Normalize flags and bind the initial resolved message."""
        self.flags = MessageFlags(self.flags)
        if self.message_reference is not None:
            self.message_reference._bind_resolved(self.referenced_message)

    @property
    def reference(self) -> MessageReference | None:
        """The reply, forward or copy reference, with `resolved` filled in.

        `None` when the message doesn't reference another message.
        """
        if self.message_reference is not None:
            self.message_reference._bind_resolved(self.referenced_message)
        return self.message_reference

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> Message:
        """Build a message from a message payload.

        Args:
            data: The message payload.
            http: The HTTP client to bind, or `None` for an unbound message.

        Returns:
            The parsed message.
        """
        author = User.from_data(data["author"], http)
        member = (
            GuildMember.from_data(
                {**data["member"], "user": data["author"]},
                http,
                guild_id=int(data["guild_id"])
                if data.get("guild_id") is not None
                else None,
            )
            if data.get("member") is not None
            else None
        )
        if member is not None:
            member.user = author
        mentions = [User.from_data(u, http) for u in data.get("mentions", [])]
        attachments = [
            Attachment.from_data(a, http) for a in data.get("attachments", [])
        ]

        # Create message first without reactions
        message = cls(
            id=int(data["id"]),
            channel_id=int(data["channel_id"]),
            content=data.get("content", ""),
            author=member if member is not None else author,
            member=member,
            timestamp=data["timestamp"],
            edited_timestamp=data.get("edited_timestamp"),
            embeds=[Embed.from_dict(item) for item in data.get("embeds", [])],
            attachments=attachments,
            mentions=mentions,
            pinned=data.get("pinned", False),
            type=_message_type(data.get("type", 0)),
            flags=MessageFlags(data.get("flags", 0)),
            mention_everyone=data.get("mention_everyone", False),
            tts=data.get("tts", False),
            nonce=data.get("nonce"),
            webhook_id=int(data["webhook_id"])
            if data.get("webhook_id") is not None
            else None,
            call=MessageCall.from_data(data["call"])
            if isinstance(data.get("call"), dict)
            else None,
            _guild_id=int(data["guild_id"])
            if data.get("guild_id") is not None
            else None,
            mention_roles=[int(item) for item in data.get("mention_roles", [])],
            nsfw_emojis=[int(item) for item in data.get("nsfw_emojis", [])],
            mention_channels=[
                ChannelMention.from_data(item)
                for item in data.get("mention_channels", [])
            ],
            message_snapshots=[
                MessageSnapshot.from_data(item, http)
                for item in data.get("message_snapshots", [])
            ],
            stickers=[
                Sticker.from_data(item, http) for item in data.get("stickers", [])
            ],
            users=[User.from_data(item, http) for item in data.get("users", [])],
            channel_type=data.get("channel_type"),
            nicks={int(k): v for k, v in (data.get("nicks") or {}).items()},
            mention_here=data.get("mention_here", False),
            _thread_data=data["thread"]
            if isinstance(data.get("thread"), dict)
            else None,
            _http=http,
            _state=getattr(http, "_state", None),
            referenced_message=(
                Message.from_data(ref_data, http)
                if (ref_data := data.get("referenced_message"))
                else (
                    DeletedReferencedMessage.from_data(
                        {
                            "id": data.get("message_reference", {}).get("message_id"),
                            "channel_id": data.get("message_reference", {}).get(
                                "channel_id"
                            ),
                            "guild_id": data.get("message_reference", {}).get(
                                "guild_id"
                            ),
                        }
                    )
                    if "referenced_message" in data
                    else None
                )
            ),
            message_reference=(
                MessageReference.from_data(ref_data)
                if (ref_data := data.get("message_reference"))
                else None
            ),
        )

        # Parse reactions and link them to the message
        reactions_data = data.get("reactions", [])
        message.reactions = [
            Reaction.from_data(r, http=http, message=message) for r in reactions_data
        ]
        message._resolve_author()

        return message

    def _resolve_author(self, *, live: bool = False) -> None:
        """Upgrade ``author`` to the cached GuildMember when the payload had none.

        Args:
            live: Whether this message is live state. Live messages share the
                cached member; HTTP snapshots get an independent copy of it.
        """
        if self.member is not None:
            self.author = self.member
            return
        if self.webhook_id is not None or self._state is None:
            return
        guild_id = self.guild_id
        if guild_id is None:
            channel = self.channel
            guild_id = channel.guild_id if channel is not None else None
        if guild_id is None:
            return
        member = self._state.get_member(guild_id, self.author.id)
        if member is None:
            return
        if not live:
            http = member._http
            member = deepcopy(member, {id(http): http} if http is not None else None)
            self._member_from_cache = True
        self.member = member
        self.author = member

    @property
    def created_at(self) -> datetime:
        """When the message was created, in UTC, read from its ID."""
        return snowflake_to_datetime(self.id)

    @property
    def channel(self) -> Channel | None:
        """The channel the message was sent in, or `None` if it isn't cached."""
        if self._channel is not None:
            return self._channel
        return (
            self._state.get_channel(self.channel_id)
            if self._state is not None
            else None
        )

    @property
    def guild(self) -> Guild | None:
        """The guild the message was sent in, or `None` if unknown or not cached."""
        if self._guild is not None:
            return self._guild
        return (
            self._state.guilds.get(self.guild_id)
            if self._state is not None and self.guild_id is not None
            else None
        )

    @property
    def guild_id(self) -> int | None:
        """The ID of the guild the message was sent in, or `None` outside guilds.

        Can also be `None` when the payload didn't include it and the guild isn't
        cached.
        """
        return self._guild.id if self._guild else self._guild_id

    @property
    def jump_url(self) -> str:
        """A link to the message in the web app.

        Private channels use ``@me`` in place of the guild ID.
        """
        guild_id = self.guild_id if self.guild_id is not None else "@me"
        return asset_url(
            self._http, "webapp", f"channels/{guild_id}/{self.channel_id}/{self.id}"
        )

    @property
    def thread(self) -> Channel | None:
        """The thread started from this message.

        Prefers the live cached thread, then the `thread` object Fluxer sends
        with the message. `None` when the message has no thread or it is
        unknown.
        """
        guild = self.guild
        cached = guild.get_thread(self.id) if guild is not None else None
        if cached is not None:
            return cached
        if self._thread is None and self._thread_data is not None:
            self._thread = _bind_thread(self._thread_data, self._http, guild)
        return self._thread

    async def create_thread(
        self,
        *,
        name: str,
        auto_archive_duration: ThreadArchiveDuration | UnsetType = UNSET,
        slowmode_delay: int | None = None,
        reason: str | None = None,
    ) -> Channel:
        """Start a public thread from this message.

        Needs `CREATE_PUBLIC_THREADS` and `READ_MESSAGE_HISTORY`. Works on
        regular messages and replies in guild text and announcement channels.

        Args:
            name: The thread name, 1 to 100 characters.
            auto_archive_duration: Minutes of inactivity before the thread is
                archived. Fluxer defaults to 4320 (3 days).
            slowmode_delay: The thread's slowmode in seconds. Defaults to the
                channel's.
            reason: The reason shown in the guild's audit log.

        Returns:
            The created thread, whose ID is this message's ID.

        Raises:
            ValueError: The message is known to be outside a guild.
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to start threads.
            HTTPException: Starting the thread failed.
        """
        channel = self.channel
        if self.guild_id is None and (channel is None or channel.guild_id is None):
            raise ValueError("Threads can only be started from guild messages")
        return await _start_thread(
            self._http,
            self.channel_id,
            self.id,
            self.guild,
            name=name,
            auto_archive_duration=auto_archive_duration,
            slowmode_delay=slowmode_delay,
            reason=reason,
        )

    async def fetch_thread(self) -> Channel:
        """Fetch the thread started from this message.

        Returns:
            The thread.

        Raises:
            RuntimeError: The message has no HTTP client.
            NotFound: No thread was started from this message.
            Forbidden: You can't see the thread.
            HTTPException: Fetching the thread failed.
        """
        return await _fetch_thread(self._http, self.id, self.guild)

    async def publish(self) -> None:
        """Publish this announcement channel message to every following channel.

        Fluxer copies the message into each following channel through its
        follower webhook, and `flags` is updated to show the message as
        published. You need `SEND_MESSAGES`, plus `MANAGE_MESSAGES` to publish
        someone else's message.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to publish the message.
            NotFound: The message doesn't exist.
            HTTPException: Publishing failed, for example because the message
                was already published.

        Note:
            A message can be published once, and only a `default` message that
            isn't a reply, forward or copy. Each channel can publish 10 messages
            in a row, then one every 6 minutes.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        data = await self._http.crosspost_message(self.channel_id, self.id)
        if isinstance(data, dict):
            self.flags = MessageFlags(data.get("flags", int(self.flags)))

    async def fetch_crosspost_source(self) -> CrosspostSourceGuild:
        """Fetch the guild a published copy came from.

        Works on a copy (``flags.is_crossposted``) and on a
        ``channel_follow_add`` system message. You don't need to be a member of
        the source guild.

        Returns:
            The public profile of the source guild.

        Raises:
            RuntimeError: The message has no HTTP client.
            NotFound: The message doesn't exist or isn't a published copy.
            HTTPException: Fetching the source failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        data = await self._http.get_crosspost_source(self.channel_id, self.id)
        return CrosspostSourceGuild.from_data(data["guild"])

    def to_reference(
        self, *, type: MessageReferenceType = MessageReferenceType.default
    ) -> MessageReference:
        """Create a `MessageReference` to this message.

        Pass the result as `reference=` to `send()` to reply to this message.

        Args:
            type: The kind of reference. `MessageReferenceType.forward` makes the
                send a forward; the default makes it a reply.

        Returns:
            The reference to this message.
        """
        return MessageReference.from_message(self, type=type)

    def to_message_reference_dict(self) -> dict[str, Any]:
        """Build the message reference payload for replying to this message.

        Returns:
            A dict with `message_id`, `channel_id` and, in a guild, `guild_id`,
            each as a string.
        """
        data: dict[str, Any] = {
            "message_id": str(self.id),
            "channel_id": str(self.channel_id),
        }
        guild_id = _message_guild_id(self)
        if guild_id is not None:
            data["guild_id"] = str(guild_id)
        return data

    async def forward(
        self,
        destination: Any,
        *,
        attachments: Sequence[Attachment | int] | None = None,
        embed_indices: Sequence[int] | None = None,
    ) -> Message:
        """Forward this message to a channel, user, member or command context.

        Fluxer copies the message into `message_snapshots` on the new message;
        the copy doesn't change when this message is edited or deleted.
        Forwards can't be edited afterwards.

        Args:
            destination: Anything with a `send(reference=...)` method, such as a
                `Channel`, `User`, `GuildMember` or `commands.Context`.
            attachments: The attachments (or attachment IDs) to copy, at most
                10. By default every attachment is copied.
            embed_indices: The indices into `embeds` to copy, at most 10. By
                default every embed is copied.

        Returns:
            The forward message sent to the destination.

        Raises:
            HTTPException: Forwarding failed, for example because you can't read
                this message or send in the destination.
        """
        reference = _forward_reference(self, attachments, embed_indices)
        return await destination.send(reference=reference)

    async def send(
        self,
        content: str | None = None,
        *,
        embed: Any | None = None,
        embeds: list[Any] | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        allowed_mentions: AllowedMentions | None = None,
        mention_author: bool | None = None,
        reference: ReferenceLike | None = None,
        **kwargs: Any,
    ) -> Message:
        """Send a message to this message's channel, without replying to it.

        Use `reply()` to reply to this message.

        Args:
            content: The message text.
            embed: A single embed to send. Don't combine with `embeds`.
            embeds: Several embeds to send.
            file: A single file to upload.
            files: Several files to upload. Ignored when `file` is given.
            allowed_mentions: Which mentions notify, merged over the client's
                `allowed_mentions`.
            mention_author: When `reference` makes this a reply, whether the
                replied-to author is notified. Overrides `replied_user` in the
                mention policy.
            reference: A message or `MessageReference` to reply to or forward.
            **kwargs: Other message fields: `flags`, `nonce`, `sticker_ids`,
                `tts`, `favorite_meme_id` or a raw `message_reference` dict.

        Returns:
            The message that was sent.

        Raises:
            RuntimeError: The message has no HTTP client.
            TypeError: Both `reference` and `message_reference` were given.
            Forbidden: You can't send messages in the channel.
            HTTPException: Sending the message failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")

        # Auto-convert single embed to embeds list
        combined_kwargs = {
            "embed": embed,
            "embeds": embeds,
            "allowed_mentions": allowed_mentions,
            "mention_author": mention_author,
            **kwargs,
        }
        combined_kwargs = process_embed_args(combined_kwargs)
        _merge_reference(reference, combined_kwargs)

        # Handle file/files parameter - convert File objects to dict format
        file_list: list[dict[str, Any]] | None = None
        if file is not None:
            file_list = [file.to_dict()]
        elif files is not None:
            file_list = [f.to_dict() for f in files]

        data = await self._http.send_message(
            self.channel_id,
            content=content,
            files=file_list,
            **combined_kwargs,
        )
        msg = _snapshot(Message.from_data, data, self._http)
        msg._channel = self.channel
        msg._cache_guild(self.guild)
        return msg

    async def reply(
        self,
        content: str | None = None,
        *,
        embed: Any | None = None,
        embeds: list[Any] | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        allowed_mentions: AllowedMentions | None = None,
        mention_author: bool | None = None,
        **kwargs: Any,
    ) -> Message:
        """Reply to this message in its channel.

        Args:
            content: The message text.
            embed: A single embed to send. Don't combine with `embeds`.
            embeds: Several embeds to send.
            file: A single file to upload.
            files: Several files to upload. Ignored when `file` is given.
            allowed_mentions: Which mentions notify, merged over the client's
                `allowed_mentions`.
            mention_author: Whether the author of this message is notified.
                Overrides `replied_user` in the mention policy.
            **kwargs: Other message fields: `flags`, `nonce`, `sticker_ids`,
                `tts` or `favorite_meme_id`.

        Returns:
            The reply that was sent.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You can't send messages in the channel.
            HTTPException: Sending the reply failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")

        # Auto-convert single embed to embeds list
        combined_kwargs = {
            "embed": embed,
            "embeds": embeds,
            "allowed_mentions": allowed_mentions,
            "mention_author": mention_author,
            **kwargs,
        }
        combined_kwargs = process_embed_args(combined_kwargs)

        # Handle file/files parameter - convert File objects to dict format
        file_list: list[dict[str, Any]] | None = None
        if file is not None:
            file_list = [file.to_dict()]
        elif files is not None:
            file_list = [f.to_dict() for f in files]

        data = await self._http.send_message(
            self.channel_id,
            content=content,
            message_reference=self.to_message_reference_dict(),
            files=file_list,
            **combined_kwargs,
        )
        msg = _snapshot(Message.from_data, data, self._http)
        msg._channel = self.channel
        msg._cache_guild(self.guild)
        return msg

    async def send_to_channel(
        self,
        channel_id: int | str,
        content: str | None = None,
        *,
        embed: Any | None = None,
        embeds: list[Any] | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        reference: ReferenceLike | None = None,
        **kwargs: Any,
    ) -> Message:
        """Send a message to another channel by ID.

        A shortcut for sending from the context of this message, such as a
        notification, without looking the channel up. To forward this message,
        use `forward()`.

        Args:
            channel_id: The ID of the channel to send to.
            content: The message text.
            embed: A single embed to send. Don't combine with `embeds`.
            embeds: Several embeds to send.
            file: A single file to upload.
            files: Several files to upload. Ignored when `file` is given.
            reference: A message or `MessageReference` to reply to or forward.
            **kwargs: Other message fields: `allowed_mentions`, `mention_author`,
                `flags`, `nonce`, `sticker_ids`, `tts`, `favorite_meme_id` or a
                raw `message_reference` dict.

        Returns:
            The message that was sent.

        Raises:
            RuntimeError: The message has no HTTP client.
            TypeError: Both `reference` and `message_reference` were given.
            Forbidden: You can't send messages in that channel.
            HTTPException: Sending the message failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")

        # Auto-convert single embed to embeds list
        combined_kwargs = {"embed": embed, "embeds": embeds, **kwargs}
        combined_kwargs = process_embed_args(combined_kwargs)
        _merge_reference(reference, combined_kwargs)

        # Handle file/files parameter - convert File objects to dict format
        file_list: list[dict[str, Any]] | None = None
        if file is not None:
            file_list = [file.to_dict()]
        elif files is not None:
            file_list = [f.to_dict() for f in files]

        data = await self._http.send_message(
            channel_id, content=content, files=file_list, **combined_kwargs
        )
        msg = _snapshot(Message.from_data, data, self._http)
        if int(channel_id) == self.channel_id:
            msg._channel = self.channel
            msg._cache_guild(self.guild)
        return msg

    async def edit(
        self, content: str | None | UnsetType = UNSET, **kwargs: Any
    ) -> Message:
        """Edit the message.

        Fields you leave out stay the same. The author can change anything;
        someone else with `MANAGE_MESSAGES` can only change the `SUPPRESS_EMBEDS`
        flag and the title and alt text of existing attachments. This message
        object isn't changed; use the returned one.

        Args:
            content: The new text. Leave it out to keep the current text; pass
                `None` to clear it.
            **kwargs: Other fields to change: `embed` or `embeds` (an `Embed`,
                list of `Embed`s or payload dicts; an empty list removes them),
                `allowed_mentions`, `flags` and `attachments` (the attachments to
                keep).

        Returns:
            The edited message.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You can't edit this message.
            NotFound: The message doesn't exist.
            HTTPException: Editing the message failed.

        Note:
            The author of a published announcement message can edit it 3 times
            in a row, then once every 20 minutes.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        kwargs = process_embed_args(kwargs)
        data = await self._http.edit_message(
            self.channel_id, self.id, content=content, **kwargs
        )
        msg = _snapshot(Message.from_data, data, self._http)
        msg._channel = self.channel
        msg._cache_guild(self.guild)
        return msg

    async def delete(self) -> None:
        """Delete the message.

        You can always delete your own messages; deleting someone else's in a
        guild needs `MANAGE_MESSAGES`.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You can't delete this message.
            NotFound: The message doesn't exist.
            HTTPException: Deleting the message failed.

        Note:
            Only `DEFAULT`, `REPLY`, `CHANNEL_PINNED_MESSAGE`, `USER_JOIN`,
            `CHANNEL_FOLLOW_ADD` and `THREAD_CREATED` messages can be deleted.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.delete_message(self.channel_id, self.id)

    async def add_reaction(self, emoji: str | PartialEmoji) -> None:
        """React to the message with an emoji.

        In a guild, adding an emoji nobody has reacted with yet needs
        `ADD_REACTIONS`, and a custom emoji also needs `USE_EXTERNAL_EMOJIS`.

        Args:
            emoji: The emoji: a Unicode emoji string, or a `PartialEmoji` for a
                custom emoji.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to add the reaction.
            NotFound: The message or emoji doesn't exist.
            HTTPException: Adding the reaction failed, for example because the
                message already has the maximum number of different emojis.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.add_reaction(self.channel_id, self.id, emoji)

    async def remove_reaction(
        self, emoji: str | PartialEmoji, user: User | int | str = "@me"
    ) -> None:
        """Remove one user's reaction from the message.

        Removing someone else's reaction only works in a guild channel and needs
        `MANAGE_MESSAGES`.

        Args:
            emoji: The emoji: a Unicode emoji string, or a `PartialEmoji` for a
                custom emoji.
            user: The user, or user ID, whose reaction to remove. Defaults to
                your own reaction.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to remove the reaction.
            NotFound: The message or reaction doesn't exist.
            HTTPException: Removing the reaction failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")

        user_id = user.id if isinstance(user, User) else user
        await self._http.delete_reaction(self.channel_id, self.id, emoji, user_id)

    async def clear_reactions(self) -> None:
        """Remove every reaction from the message.

        This only works in a guild channel and needs `MANAGE_MESSAGES`.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to clear reactions, or the
                message is in a private channel.
            NotFound: The message doesn't exist.
            HTTPException: Clearing the reactions failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.delete_all_reactions(self.channel_id, self.id)

    async def clear_reaction(self, emoji: str | PartialEmoji) -> None:
        """Remove every user's reaction with one emoji from the message.

        This only works in a guild channel and needs `MANAGE_MESSAGES`.

        Args:
            emoji: The emoji: a Unicode emoji string, or a `PartialEmoji` for a
                custom emoji.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to clear reactions, or the
                message is in a private channel.
            NotFound: The message doesn't exist.
            HTTPException: Clearing the reactions failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.delete_all_reactions_for_emoji(self.channel_id, self.id, emoji)

    async def pin(self) -> None:
        """Pin the message to its channel and set `pinned` to `True`.

        In a guild this needs `PIN_MESSAGES`. Only `DEFAULT` and `REPLY` messages
        can be pinned, and Fluxer posts a `CHANNEL_PINNED_MESSAGE` system message.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to pin messages.
            NotFound: The message doesn't exist.
            HTTPException: Pinning the message failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.pin_message(self.channel_id, self.id)
        self.pinned = True

    async def unpin(self) -> None:
        """Unpin the message from its channel and set `pinned` to `False`.

        In a guild this needs `PIN_MESSAGES`.

        Raises:
            RuntimeError: The message has no HTTP client.
            Forbidden: You don't have permission to unpin messages.
            NotFound: The message doesn't exist or isn't pinned.
            HTTPException: Unpinning the message failed.
        """
        if self._http is None:
            raise RuntimeError("Message is not bound to an HTTP client")
        await self._http.unpin_message(self.channel_id, self.id)
        self.pinned = False

    # Internal methods for handling reaction updates from gateway events
    def _add_reaction(
        self, data: dict[str, Any], emoji: PartialEmoji, user_id: int
    ) -> Reaction:
        """Record a reaction add from the gateway on this message.

        Args:
            data: The gateway reaction payload (unused).
            emoji: The emoji that was added.
            user_id: The ID of the user who reacted.

        Returns:
            The reaction that was added or updated.
        """
        # Find existing reaction with this emoji
        for reaction in self.reactions:
            if reaction.emoji == emoji:
                # Update existing reaction
                reaction.count += 1
                if user_id == getattr(self._http, "_user_id", None):
                    reaction.me = True
                return reaction

        # Create new reaction
        reaction = Reaction(
            emoji=emoji, count=1, me=False, _message=self, _http=self._http
        )
        self.reactions.append(reaction)
        return reaction

    def _remove_reaction(
        self, data: dict[str, Any], emoji: PartialEmoji, user_id: int
    ) -> Reaction:
        """Record a reaction removal from the gateway on this message.

        Args:
            data: The gateway reaction payload (unused).
            emoji: The emoji that was removed.
            user_id: The ID of the user who removed their reaction.

        Returns:
            The reaction that was updated or removed.

        Raises:
            ValueError: The message has no reaction with that emoji.
        """
        # Find the reaction
        for i, reaction in enumerate(self.reactions):
            if reaction.emoji == emoji:
                reaction.count -= 1
                if user_id == getattr(self._http, "_user_id", None):
                    reaction.me = False

                # Remove reaction if count reaches 0
                if reaction.count <= 0:
                    self.reactions.pop(i)

                return reaction

        raise ValueError(f"Reaction {emoji} not found on message")

    def _cache_guild(self, guild: Guild | None) -> None:
        """Attach the cached guild to this message and its referenced message."""
        self._guild = guild
        if guild is not None:
            self._guild_id = guild.id
        if self.member is not None and guild is not None:
            self.member.guild_id = guild.id
        if isinstance(self.referenced_message, Message):
            self.referenced_message._cache_guild(guild)

    def _clear_emoji(self, emoji: PartialEmoji) -> Reaction | None:
        """Drop every reaction with one emoji from this message.

        Args:
            emoji: The emoji to clear.

        Returns:
            The removed reaction, or `None` if the message had none with that
            emoji.
        """
        for i, reaction in enumerate(self.reactions):
            if reaction.emoji == emoji:
                return self.reactions.pop(i)
        return None


__all__ = (
    "ChannelMention",
    "MessageCall",
    "MessageReference",
    "DeletedReferencedMessage",
    "MessageSnapshot",
    "PartialMessage",
    "Message",
)
