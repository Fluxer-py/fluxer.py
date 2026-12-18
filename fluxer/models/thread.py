"""Thread metadata and thread membership models.

A Fluxer thread is a channel object, so threads use the unified `Channel`
model. This module holds the thread-specific pieces: the archive state, a
user's membership in a thread and a page of thread search results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from ..utils import _try_parse_time as parse_time

if TYPE_CHECKING:
    from ..state import ConnectionState
    from .channel import Channel
    from .member import GuildMember
    from .message import Message


ThreadArchiveDuration = Literal[60, 1440, 4320, 10080]
"""Minutes of inactivity before a thread archives: 1 hour, 1 day, 3 days or 1 week."""


def _maybe_int(value: Any) -> int | None:
    return int(value) if value is not None else None


@dataclass(slots=True)
class ThreadMetadata:
    """Archive and lock state of a thread.

    You get this from a thread channel's `thread_metadata`; you don't create it
    yourself.

    Attributes:
        archived: Whether the thread is archived.
        auto_archive_duration: Minutes of inactivity before the thread archives
            (60, 1440, 4320 or 10080), or `None` when the payload omits it.
        archive_timestamp: When the thread was last archived, unarchived, or
            given a new auto archive duration, in UTC. `None` when unknown.
        locked: Whether the thread is locked, so only members with Manage
            Threads can unarchive it.
        invitable: Whether non-moderators can add other members to the thread.
            Only set on private threads; `None` otherwise.
        create_timestamp: When the thread was created, in UTC. `None` when the
            payload omits it.
    """

    archived: bool = False
    auto_archive_duration: int | None = None
    archive_timestamp: datetime | None = None
    locked: bool = False
    invitable: bool | None = None
    create_timestamp: datetime | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> ThreadMetadata:
        """Build thread metadata from its decoded payload.

        Args:
            data: The thread metadata object.

        Returns:
            The parsed metadata.
        """
        return cls(
            archived=bool(data.get("archived", False)),
            auto_archive_duration=data.get("auto_archive_duration"),
            archive_timestamp=parse_time(data.get("archive_timestamp")),
            locked=bool(data.get("locked", False)),
            invitable=data.get("invitable"),
            create_timestamp=parse_time(data.get("create_timestamp")),
        )


@dataclass(slots=True)
class ThreadMember:
    """A user's membership in a thread.

    You get these from a thread's member list, `Channel.fetch_members()` and
    the thread member events; you don't create them yourself.

    Like the equivalent, `id` is the member's user ID. Fluxer's own thread member
    object names the thread `id` and the user `user_id`; both are mapped here.

    Attributes:
        id: The ID of the user.
        thread_id: The ID of the thread.
        joined_at: When the user last joined the thread, in UTC. `None` when
            the payload omits it.
        flags: The thread member flags as a raw integer.
        muted: Whether the user muted the thread. Only set on the current
            user's own membership; `None` otherwise.
        mute_config: The raw mute settings (such as when the mute ends). Only
            set on the current user's own membership; `None` otherwise.
        guild_id: The ID of the thread's guild, or `None` when unknown.
        raw_data: The thread member payload this object was built from.
    """

    id: int
    thread_id: int
    joined_at: datetime | None = None
    flags: int = 0
    muted: bool | None = None
    mute_config: dict[str, Any] | None = None
    guild_id: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)
    _member: GuildMember | None = field(default=None, repr=False, compare=False)
    _state: ConnectionState | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        *,
        thread_id: int | None = None,
        user_id: int | None = None,
        guild_id: int | None = None,
        state: ConnectionState | None = None,
    ) -> ThreadMember:
        """Build a thread member from its decoded payload.

        Args:
            data: Thread member object.
            thread_id: Thread ID for payloads that omit ``id``.
            user_id: User ID for payloads that omit ``user_id``.
            guild_id: Guild ID for payloads that omit ``guild_id``.
            state: Live state used to resolve the thread and guild member.

        Returns:
            The parsed thread member.

        Raises:
            ValueError: Neither the payload nor the arguments give a user ID
                and a thread ID.
        """
        resolved_user = _maybe_int(data.get("user_id")) or user_id
        resolved_thread = _maybe_int(data.get("id")) or thread_id
        if resolved_user is None or resolved_thread is None:
            raise ValueError("A thread member needs both a user ID and a thread ID")
        return cls(
            id=resolved_user,
            thread_id=resolved_thread,
            joined_at=parse_time(data.get("join_timestamp")),
            flags=int(data.get("flags", 0) or 0),
            muted=data.get("muted"),
            mute_config=data.get("mute_config"),
            guild_id=_maybe_int(data.get("guild_id")) or guild_id,
            raw_data=data,
            _state=state,
        )

    @property
    def thread(self) -> Channel | None:
        """The thread this membership belongs to.

        `None` when the thread isn't cached.
        """
        if self._state is None:
            return None
        return self._state.channels.get(self.thread_id)

    @property
    def member(self) -> GuildMember | None:
        """The guild member behind this membership.

        Taken from the payload when it carried one, otherwise from the member
        cache. `None` when neither has it.
        """
        if self._member is not None:
            return self._member
        if self._state is None:
            return None
        return self._state.get_member(self.guild_id, self.id)

    @property
    def mention(self) -> str:
        """The string that mentions this user, such as `<@123>`."""
        return f"<@{self.id}>"


@dataclass(slots=True)
class ThreadSearchResult:
    """One page of `Channel.search_threads()` results.

    While Fluxer builds the guild's thread index, `indexing` is `True`, the
    page is empty and `retry_after` says how long to wait before retrying.

    Attributes:
        threads: The matching thread channels on this page. `thread.me` is
            set for threads the current user has joined.
        has_more: Whether more threads match after this page.
        total_results: The total number of matching threads across all pages.
        first_messages: The first message of each returned forum post.
        indexing: Whether Fluxer is still building the thread index.
        retry_after: Seconds to wait before retrying while `indexing` is
            `True`; `None` otherwise.
    """

    threads: list[Channel] = field(default_factory=list)
    has_more: bool = False
    total_results: int = 0
    first_messages: list[Message] = field(default_factory=list)
    indexing: bool = False
    retry_after: float | None = None


__all__ = (
    "ThreadArchiveDuration",
    "ThreadMember",
    "ThreadMetadata",
    "ThreadSearchResult",
)
