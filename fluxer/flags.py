"""Wrappers for Fluxer bit-flag fields: message, attachment and channel flags.

Each wrapper keeps the raw integer in `value` and exposes one read-only boolean
property per documented flag. Unknown bits are kept in `value`.
"""

from __future__ import annotations

from .enums import Intents as Intents


class BaseFlags:
    """Base class of the flag wrappers.

    Flags compare equal to flags of the same class, or to a plain integer, with
    the same value. `int(flags)` gives the raw integer.

    Attributes:
        value: The raw flags integer, including bits fluxer.py has no property for.
    """

    value: int

    def __init__(self, value: int | BaseFlags = 0) -> None:
        """Wrap a flags integer.

        Args:
            value: The raw flags integer, or another flags object to copy the
                value from. Defaults to ``0`` (no flags).
        """
        self.value = int(value)

    def __int__(self) -> int:
        """Return the raw flags integer."""
        return self.value

    def __eq__(self, other: object) -> bool:
        """Return whether `other` holds the same value.

        Args:
            other: Flags of the same class, or a plain integer.
        """
        if isinstance(other, BaseFlags):
            return type(self) is type(other) and self.value == other.value
        if isinstance(other, int) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self) -> int:
        """Hash by the raw value."""
        return hash(self.value)

    def __repr__(self) -> str:
        """Return a debug representation showing the class and value."""
        return f"<{type(self).__name__} value={self.value}>"


class MessageFlags(BaseFlags):
    """The flags of a message, as found in `Message.flags`."""

    @property
    def crossposted(self) -> bool:
        """Whether the message was published to the channels that follow its channel."""
        return bool(self.value & (1 << 0))

    @property
    def is_crossposted(self) -> bool:
        """Whether the message is a copy from a followed announcement channel."""
        return bool(self.value & (1 << 1))

    @property
    def source_message_deleted(self) -> bool:
        """Whether the published message this copy came from was deleted."""
        return bool(self.value & (1 << 3))

    @property
    def has_thread(self) -> bool:
        """Whether a thread was started from the message."""
        return bool(self.value & (1 << 5))

    @property
    def failed_to_mention_some_roles_in_thread(self) -> bool:
        """Whether some members of a mentioned role weren't added to the thread."""
        return bool(self.value & (1 << 8))

    @property
    def suppress_embeds(self) -> bool:
        """Whether the message's embeds are hidden."""
        return bool(self.value & (1 << 2))

    @property
    def suppress_notifications(self) -> bool:
        """Whether the message was sent without mention notifications."""
        return bool(self.value & (1 << 12))

    @property
    def voice_message(self) -> bool:
        """Whether the message is a voice message."""
        return bool(self.value & (1 << 13))


class AttachmentFlags(BaseFlags):
    """The flags of an attachment, as found in `Attachment.flags`."""

    @property
    def is_spoiler(self) -> bool:
        """Whether the attachment is marked as a spoiler."""
        return bool(self.value & (1 << 3))

    @property
    def contains_explicit_media(self) -> bool:
        """Whether Fluxer flagged the attachment as explicit media."""
        return bool(self.value & (1 << 4))

    @property
    def is_animated(self) -> bool:
        """Whether the attachment is animated, such as a GIF."""
        return bool(self.value & (1 << 5))


class ChannelFlags(BaseFlags):
    """The flags of a channel, as found in `Channel.flags`.

    They are used on forum and media channels and on forum posts.
    """

    @property
    def pinned(self) -> bool:
        """Whether this forum post is the pinned post of its channel."""
        return bool(self.value & (1 << 1))

    @property
    def require_tag(self) -> bool:
        """Whether new posts in this forum, and tag changes on posts, need a tag."""
        return bool(self.value & (1 << 4))

    @property
    def hide_media_download_options(self) -> bool:
        """Whether clients hide this media channel's media download options."""
        return bool(self.value & (1 << 15))


class PublicUserFlags(BaseFlags):
    """Placeholder for user flags, kept for compatibility.

    It has no named flags yet; only the raw `value` is available.
    """

    pass


class SystemChannelFlags(BaseFlags):
    """Placeholder for guild system channel flags, kept for compatibility.

    It has no named flags yet; only the raw `value` is available.
    """

    pass


class MemberCacheFlags(BaseFlags):
    """Placeholder for member cache settings, kept for compatibility.

    fluxer.py doesn't read these flags, so they don't change what is cached.
    """

    @classmethod
    def none(cls) -> "MemberCacheFlags":
        """Create flags with nothing set.

        Returns:
            Flags with a value of ``0``.
        """
        return cls(0)

    @classmethod
    def all(cls) -> "MemberCacheFlags":
        """Create flags with everything set.

        Returns:
            Flags with a value of ``1``.
        """
        return cls(1)


__all__ = (
    "BaseFlags",
    "MessageFlags",
    "AttachmentFlags",
    "ChannelFlags",
    "PublicUserFlags",
    "SystemChannelFlags",
    "MemberCacheFlags",
    "Intents",
)
