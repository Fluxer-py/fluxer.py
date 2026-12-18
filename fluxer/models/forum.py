"""Forum and media channel models: tags, default reactions and new posts.

Forum and media channels are channel objects, so they use the unified
`Channel` model. This module holds the pieces only forums have: tags, the
data returned when creating a post, and per-post creator data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple, Union

from .emoji import Emoji
from .reaction import PartialEmoji

if TYPE_CHECKING:
    from ..http import HTTPClient
    from .channel import Channel
    from .member import GuildMember
    from .message import Message

EmojiInput = Union[str, PartialEmoji, Emoji]
"""An emoji argument: a Unicode emoji, ``<:name:id>`` text, or an emoji object."""

_CUSTOM_EMOJI = re.compile(r"^<(a?):([^:]*):(\d+)>$")


def _to_partial_emoji(emoji: EmojiInput) -> PartialEmoji:
    if isinstance(emoji, PartialEmoji):
        return emoji
    if isinstance(emoji, Emoji):
        return PartialEmoji(name=emoji.name, id=emoji.id, animated=emoji.animated)
    if isinstance(emoji, str):
        match = _CUSTOM_EMOJI.match(emoji)
        if match is not None:
            animated, name, emoji_id = match.groups()
            return PartialEmoji(name=name, id=int(emoji_id), animated=bool(animated))
        return PartialEmoji(name=emoji, unicode=emoji)
    raise TypeError(
        f"emoji must be a str, PartialEmoji or Emoji, not {type(emoji).__name__}"
    )


def _emoji_fields(emoji: EmojiInput | None) -> dict[str, Any]:
    """Return the ``emoji_id``/``emoji_name`` pair Fluxer uses for forum emojis."""
    if emoji is None:
        return {"emoji_id": None, "emoji_name": None}
    partial = _to_partial_emoji(emoji)
    if partial.id is not None:
        return {"emoji_id": str(partial.id), "emoji_name": None}
    return {"emoji_id": None, "emoji_name": partial.name}


def _emoji_from_fields(
    data: dict[str, Any], http: HTTPClient | None = None
) -> PartialEmoji | None:
    emoji_id = data.get("emoji_id")
    emoji_name = data.get("emoji_name")
    if emoji_id:
        return PartialEmoji(name=emoji_name, id=int(emoji_id), _http=http)
    if emoji_name:
        return PartialEmoji(name=emoji_name, unicode=emoji_name, _http=http)
    return None


class ForumTag:
    """A tag that posts in a forum or media channel can apply.

    Build one to pass in ``Channel.edit(available_tags=...)``; tags read from
    a channel come from ``Channel.available_tags``.

    Tags compare equal and hash by `id`; `str(tag)` gives its name.

    Attributes:
        id: The tag ID, or `0` for a tag you built that hasn't been created yet.
        name: The tag name, 1 to 50 characters and unique within the channel.
        moderated: Whether only thread moderators can apply or remove the tag.
        emoji: The tag's emoji, or `None` when it has none.
    """

    __slots__ = ("id", "name", "moderated", "emoji")

    def __init__(
        self,
        *,
        name: str,
        emoji: EmojiInput | None = None,
        moderated: bool = False,
    ) -> None:
        """Create a tag to add with ``Channel.edit(available_tags=...)``.

        Args:
            name: The tag name, 1 to 50 characters.
            emoji: A Unicode emoji, `<:name:id>` text, or a custom emoji
                object of the guild. `None` for no emoji.
            moderated: Whether only thread moderators can apply the tag.

        Raises:
            TypeError: `emoji` is not a `str`, `PartialEmoji` or `Emoji`.
        """
        self.id: int = 0
        self.name: str = name
        self.moderated: bool = moderated
        self.emoji: PartialEmoji | None = (
            _to_partial_emoji(emoji) if emoji is not None else None
        )

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> ForumTag:
        """Build a tag from a Fluxer forum tag object.

        Args:
            data: The forum tag object.
            http: HTTP client bound to a custom emoji, for its image URL.

        Returns:
            The parsed tag.
        """
        self = cls.__new__(cls)
        self.id = int(data["id"])
        self.name = data["name"]
        self.moderated = bool(data.get("moderated", False))
        self.emoji = _emoji_from_fields(data, http)
        return self

    def to_dict(self) -> dict[str, Any]:
        """Convert the tag to a Fluxer forum tag object.

        A tag that hasn't been created yet (`id` is `0`) is sent without an `id`.

        Returns:
            The tag payload, as sent in `available_tags`.
        """
        data: dict[str, Any] = {"name": self.name, "moderated": self.moderated}
        data.update(_emoji_fields(self.emoji))
        if self.id:
            data["id"] = str(self.id)
        return data

    def __eq__(self, other: object) -> bool:
        """Compare tags by ID.

        Args:
            other: Object to compare with.

        Returns:
            Whether both are tags with the same ID.
        """
        return isinstance(other, ForumTag) and self.id == other.id

    def __hash__(self) -> int:
        """Hash by ID.

        Returns:
            The hash of the tag ID.
        """
        return hash(self.id)

    def __str__(self) -> str:
        """Return the tag name.

        Returns:
            The name.
        """
        return self.name

    def __repr__(self) -> str:
        """Return a debugging representation.

        Returns:
            The representation.
        """
        return (
            f"<ForumTag id={self.id} name={self.name!r} emoji={self.emoji!r} "
            f"moderated={self.moderated}>"
        )


@dataclass(slots=True)
class ForumPostData:
    """The creator and first message of a forum post.

    You get these from `Channel.fetch_post_data()`, keyed by post ID.

    Attributes:
        owner: The guild member who created the post, or `None` for a post a
            webhook created or when the creator left the guild.
        first_message: The post's first message, or `None` when it was deleted.
    """

    owner: GuildMember | None = None
    first_message: Message | None = None


class ThreadWithMessage(NamedTuple):
    """A new forum post and its first message, from `Channel.create_post()`.

    Attributes:
        thread: The new post, a thread channel.
        message: The post's first message. Its ID is the same as the post's ID.
    """

    thread: Channel
    message: Message


__all__ = ("EmojiInput", "ForumPostData", "ForumTag", "ThreadWithMessage")
