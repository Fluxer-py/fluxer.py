"""Message reactions: `PartialEmoji`, `Reaction` and the raw reaction event payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..asset import Asset, _AssetBacked
from .member import GuildMember
from .user import User

if TYPE_CHECKING:
    from ..http import HTTPClient
    from .message import Message


@dataclass(slots=True)
class PartialEmoji(_AssetBacked):
    """An emoji as it appears in a reaction: a Unicode emoji or a custom one.

    Unlike `Emoji`, this only carries what the reaction payload sends, so a custom
    emoji may belong to a guild the bot isn't in. Two partial emojis are equal
    when their IDs match or, for Unicode emojis, when their names match.

    Attributes:
        name: The emoji name. For a Unicode emoji this is the emoji character
            itself; for a custom emoji it is the custom name. `None` if the
            payload had no name.
        id: The custom emoji's ID, or `None` for a Unicode emoji.
        animated: Whether the custom emoji is animated. Always `False` for
            Unicode emojis.
        unicode: The emoji character for a Unicode emoji, or `None` for a
            custom emoji.
    """

    name: str | None = None
    id: int | None = None
    animated: bool = False
    unicode: str | None = None
    _http: HTTPClient | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> PartialEmoji:
        """Build a partial emoji from an emoji payload.

        Args:
            data: The emoji payload (`id`, `name`, `animated`).
            http: The HTTP client used to build custom emoji image URLs.

        Returns:
            The parsed partial emoji.
        """
        emoji_id = data.get("id")
        return cls(
            name=data.get("name"),
            id=int(emoji_id) if emoji_id else None,
            animated=data.get("animated", False),
            unicode=data.get("name") if not emoji_id else None,
            _http=http,
        )

    @property
    def asset(self) -> Asset | None:
        """The custom emoji image as an `Asset`, or `None` for a Unicode emoji."""
        if self.id is None:
            return None
        return Asset._from_emoji(self._http, self.id, self.animated)

    @property
    def url(self) -> str | None:
        """The URL of the custom emoji image, or `None` for a Unicode emoji."""
        asset = self.asset
        return asset.url if asset else None

    def _require_asset(self) -> Asset:
        asset = self.asset
        if asset is None:
            raise ValueError("A Unicode emoji has no image to download")
        return asset

    @property
    def is_unicode_emoji(self) -> bool:
        """Whether this is a Unicode emoji (it has no ID)."""
        return self.id is None

    @property
    def is_custom_emoji(self) -> bool:
        """Whether this is a custom emoji (it has an ID)."""
        return self.id is not None

    def __str__(self) -> str:
        """Return the emoji as message text.

        A Unicode emoji returns its character; a custom emoji returns markup such
        as ``<:name:123>``.
        """
        if self.is_unicode_emoji:
            return self.name or ""
        return f"<{'a' if self.animated else ''}:{self.name}:{self.id}>"

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is the same emoji (same ID, or same Unicode name).

        Args:
            other: The object to compare with.
        """
        if isinstance(other, PartialEmoji):
            return (
                self.id == other.id
                if self.id is not None
                else other.id is None and self.name == other.name
            )
        return False

    def __hash__(self) -> int:
        """Hash by ID, or by name for a Unicode emoji."""
        return hash(self.id) if self.id is not None else hash((None, self.name))


@dataclass(slots=True)
class Reaction:
    """One emoji's reactions on a message.

    You get these from `Message.reactions`; don't create them yourself. Two
    reactions are equal when their emojis are equal.

    Attributes:
        emoji: The emoji people reacted with.
        count: How many users reacted with this emoji.
        me: Whether the current user reacted with this emoji.
    """

    emoji: PartialEmoji
    count: int = 0
    me: bool = False

    _message: Message | None = field(default=None, repr=False)
    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        message: Message | None = None,
    ) -> Reaction:
        """Build a reaction from a reaction payload.

        Args:
            data: The reaction payload (`emoji`, `count`, `me`).
            http: The HTTP client to bind, or `None` for an unbound reaction.
            message: The message the reaction is on.

        Returns:
            The parsed reaction.
        """
        emoji = PartialEmoji.from_data(data["emoji"], http)
        return cls(
            emoji=emoji,
            count=data.get("count", 0),
            me=data.get("me", False),
            _message=message,
            _http=http,
        )

    @property
    def message(self) -> Message | None:
        """The message this reaction is on, or `None` if it wasn't attached."""
        return self._message

    async def remove(self, user: User | int | str) -> None:
        """Remove this emoji's reaction from one user.

        Removing someone else's reaction only works in a guild channel and needs
        `MANAGE_MESSAGES`.

        Args:
            user: The user, or user ID, whose reaction to remove.

        Raises:
            RuntimeError: The reaction has no HTTP client or no message.
            Forbidden: You don't have permission to remove the reaction.
            NotFound: The message or reaction doesn't exist.
            HTTPException: Removing the reaction failed.
        """
        if not self._http or not self._message:
            raise RuntimeError("Cannot remove reaction without HTTPClient and Message")

        user_id = user.id if isinstance(user, User) else user
        await self._http.delete_reaction(
            self._message.channel_id, self._message.id, self.emoji, user_id
        )

    async def clear(self) -> None:
        """Remove every user's reaction with this emoji from the message.

        This only works in a guild channel and needs `MANAGE_MESSAGES`.

        Raises:
            RuntimeError: The reaction has no HTTP client or no message.
            Forbidden: You don't have permission to clear reactions, or the
                message is in a private channel.
            NotFound: The message doesn't exist.
            HTTPException: Clearing the reactions failed.
        """
        if not self._http or not self._message:
            raise RuntimeError("Cannot clear reaction without HTTPClient and Message")

        await self._http.delete_all_reactions_for_emoji(
            self._message.channel_id, self._message.id, self.emoji
        )

    def __str__(self) -> str:
        """Return the reaction's emoji as message text."""
        return str(self.emoji)

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is a reaction with the same emoji.

        Args:
            other: The object to compare with.
        """
        if isinstance(other, Reaction):
            return self.emoji == other.emoji
        return False

    def __hash__(self) -> int:
        """Hash by the reaction's emoji."""
        return hash(self.emoji)


@dataclass(slots=True)
class RawReactionActionEvent:
    """The payload of `on_raw_reaction_add` and `on_raw_reaction_remove`.

    These events fire even when the message isn't in the message cache.

    Attributes:
        message_id: The ID of the message the reaction is on.
        channel_id: The ID of the channel the message is in.
        guild_id: The ID of the guild, or `None` in a private channel.
        user_id: The ID of the user who added or removed the reaction.
        emoji: The emoji of the reaction.
        event_type: `"REACTION_ADD"` or `"REACTION_REMOVE"`.
        member: The reacting member, when the event is in a guild and the
            payload includes one; otherwise `None`.
    """

    message_id: int
    channel_id: int
    guild_id: int | None
    user_id: int
    emoji: PartialEmoji
    event_type: str  # "REACTION_ADD" or "REACTION_REMOVE"
    member: GuildMember | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], event_type: str, http: HTTPClient | None = None
    ) -> RawReactionActionEvent:
        """Build the event from a reaction add or remove gateway payload.

        Args:
            data: The gateway event payload.
            event_type: `"REACTION_ADD"` or `"REACTION_REMOVE"`.
            http: The HTTP client used to build custom emoji image URLs.

        Returns:
            The parsed event.
        """
        emoji = PartialEmoji.from_data(data["emoji"], http)
        guild_id = int(data["guild_id"]) if data.get("guild_id") else None
        member_data = data.get("member")
        return cls(
            message_id=int(data["message_id"]),
            channel_id=int(data["channel_id"]),
            guild_id=guild_id,
            user_id=int(data["user_id"]),
            emoji=emoji,
            event_type=event_type,
            member=GuildMember.from_data(member_data, guild_id=guild_id)
            if isinstance(member_data, dict)
            and isinstance(member_data.get("user"), dict)
            else None,
        )


@dataclass(slots=True)
class RawReactionClearEvent:
    """The payload of `on_raw_reaction_clear`: every reaction was removed.

    Attributes:
        message_id: The ID of the message whose reactions were cleared.
        channel_id: The ID of the channel the message is in.
        guild_id: The ID of the guild, or `None` in a private channel.
    """

    message_id: int
    channel_id: int
    guild_id: int | None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> RawReactionClearEvent:
        """Build the event from a reaction remove-all gateway payload.

        Args:
            data: The gateway event payload.

        Returns:
            The parsed event.
        """
        return cls(
            message_id=int(data["message_id"]),
            channel_id=int(data["channel_id"]),
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
        )


@dataclass(slots=True)
class RawReactionClearEmojiEvent:
    """The payload of `on_raw_reaction_clear_emoji`: one emoji's reactions were removed.

    Attributes:
        message_id: The ID of the message the reactions were removed from.
        channel_id: The ID of the channel the message is in.
        guild_id: The ID of the guild, or `None` in a private channel.
        emoji: The emoji whose reactions were removed.
    """

    message_id: int
    channel_id: int
    guild_id: int | None
    emoji: PartialEmoji

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> RawReactionClearEmojiEvent:
        """Build the event from a reaction remove-emoji gateway payload.

        Args:
            data: The gateway event payload.
            http: The HTTP client used to build custom emoji image URLs.

        Returns:
            The parsed event.
        """
        emoji = PartialEmoji.from_data(data["emoji"], http)
        return cls(
            message_id=int(data["message_id"]),
            channel_id=int(data["channel_id"]),
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
            emoji=emoji,
        )


__all__ = (
    "PartialEmoji",
    "Reaction",
    "RawReactionActionEvent",
    "RawReactionClearEvent",
    "RawReactionClearEmojiEvent",
)
