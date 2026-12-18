"""Payload objects for the `on_raw_*` events.

Raw events fire whether or not the affected message, member or thread is cached,
like the equivalent. Each payload carries the IDs from the gateway event, the
original payload, and the cached object when the library has one.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from .enums import Status
from .models.presence import CustomStatus

if TYPE_CHECKING:
    from .models.channel import Channel
    from .models.guild import Guild
    from .models.member import GuildMember
    from .models.message import Message
    from .models.user import User


def _maybe_int(value: Any) -> int | None:
    return int(value) if value is not None else None


class RawMessageDeleteEvent:
    """The payload of `on_raw_message_delete`, from a Message Delete event.

    It fires for every deleted message, cached or not; `on_message_delete` fires
    only when the message was cached.

    Attributes:
        message_id: The ID of the deleted message.
        channel_id: The ID of the channel the message was in.
        guild_id: The ID of the guild the channel belongs to, or `None` in a DM
            or group DM.
        cached_message: The deleted message from the message cache, or `None`
            when it wasn't cached.
        raw_data: The Message Delete payload.
    """

    message_id: int | None
    channel_id: int | None
    guild_id: int | None

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Build the payload from a Message Delete event.

        Args:
            data: The Message Delete payload.
        """
        self.message_id = _maybe_int(data.get("id"))
        self.channel_id = _maybe_int(data.get("channel_id"))
        self.guild_id = _maybe_int(data.get("guild_id"))
        self.cached_message: Message | None = None
        self.raw_data: Mapping[str, Any] = data


class RawBulkMessageDeleteEvent:
    """The payload of `on_raw_bulk_message_delete`, from Message Delete Bulk.

    It fires for every bulk delete, cached or not; `on_bulk_message_delete`
    fires only when at least one of the messages was cached.

    Attributes:
        message_ids: The IDs of the deleted messages.
        channel_id: The ID of the channel the messages were in.
        guild_id: The ID of the guild the channel belongs to, or `None` when
            the payload has none.
        cached_messages: The deleted messages that were in the message cache.
            Empty when none were cached.
        raw_data: The Message Delete Bulk payload.
    """

    message_ids: list[int]
    channel_id: int | None
    guild_id: int | None

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Build the payload from a Message Delete Bulk event.

        Args:
            data: The Message Delete Bulk payload.
        """
        raw_ids = data.get("ids", data.get("message_ids", []))
        ids = raw_ids if isinstance(raw_ids, Iterable) else []
        self.message_ids = [int(value) for value in ids]
        self.channel_id = _maybe_int(data.get("channel_id"))
        self.guild_id = _maybe_int(data.get("guild_id"))
        self.cached_messages: list[Message] = []
        self.raw_data: Mapping[str, Any] = data


class RawMessageUpdateEvent:
    """The payload of `on_raw_message_edit`, from a Message Update event.

    It fires for every edit, cached or not; `on_message_edit` fires only when
    the message was cached.

    Attributes:
        message_id: The ID of the edited message.
        channel_id: The ID of the channel the message is in.
        guild_id: The ID of the guild the channel belongs to, or `None` in a DM
            or group DM.
        data: The Message Update payload, the full updated message object.
        message: The updated message, built from `data` and stored in the
            message cache.
        cached_message: A copy of the message as it was before the edit, or
            `None` when it wasn't cached.
    """

    message_id: int | None
    channel_id: int | None
    guild_id: int | None

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Build the payload from a Message Update event.

        Args:
            data: The Message Update payload.
        """
        self.message_id = _maybe_int(data.get("id"))
        self.channel_id = _maybe_int(data.get("channel_id"))
        self.guild_id = _maybe_int(data.get("guild_id"))
        self.data: Mapping[str, Any] = data
        self.message: Message | None = None
        self.cached_message: Message | None = None


class RawMemberRemoveEvent:
    """The payload of `on_raw_member_remove`, from a Guild Member Remove event.

    It fires whenever a member leaves, is kicked or is banned, cached or not;
    `on_member_remove` fires only when the member was cached.

    Attributes:
        guild_id: The ID of the guild the user left.
        user: The cached member when there was one, otherwise the user. Fluxer
            sends only the user ID, so a user that isn't cached has only `id`
            set.
        raw_data: The Guild Member Remove payload.
    """

    def __init__(self, data: Mapping[str, Any], user: User | GuildMember) -> None:
        """Build the payload from a Guild Member Remove event.

        Args:
            data: The Guild Member Remove payload.
            user: The cached member, or the user resolved from the payload.
        """
        self.guild_id: int = int(data["guild_id"])
        self.user: User | GuildMember = user
        self.raw_data: Mapping[str, Any] = data


class RawTypingEvent:
    """The payload of `on_raw_typing`, from a Typing Start event.

    It fires for every Typing Start; `on_typing` fires only when both the
    channel and the user are known.

    Attributes:
        channel_id: The ID of the channel the user is typing in.
        user_id: The ID of the user who started typing.
        timestamp: When the user started typing, in UTC.
        guild_id: The ID of the guild the channel belongs to, or `None` in a DM
            or group DM.
        user: The typing member (in a guild) or user, from the cache or the
            payload's member object. `None` when neither has it.
        raw_data: The Typing Start payload.
    """

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Build the payload from a Typing Start event.

        Args:
            data: The Typing Start payload.
        """
        self.channel_id: int = int(data["channel_id"])
        self.user_id: int = int(data["user_id"])
        self.timestamp: datetime = datetime.fromtimestamp(
            float(data.get("timestamp", 0)), tz=timezone.utc
        )
        self.guild_id: int | None = _maybe_int(data.get("guild_id"))
        self.user: User | GuildMember | None = None
        self.raw_data: Mapping[str, Any] = data


class RawPresenceUpdateEvent:
    """The payload of `on_raw_presence_update`, from a Presence Update event.

    It fires for every Presence Update, whether or not the member is cached;
    `on_presence_update` fires only for cached members. Presences inside
    Presence Update Bulk and member chunks update the cache without this event.

    Attributes:
        user_id: The ID of the user the presence belongs to.
        guild_id: The ID of the guild the presence came through, or `None`.
        guild: The cached guild for `guild_id`, or `None` when there is no
            guild or it isn't cached.
        status: The user's status. An unknown status string becomes
            `Status.offline`.
        raw_status: The status exactly as Fluxer sent it, such as `"online"`
            or `"dnd"`.
        mobile: Whether the user's active status comes from a mobile session.
        afk: Whether every one of the user's sessions is away. Always `False`
            when `mobile` is `True`.
        custom_status: The user's custom status, or `None` when they have none
            or are offline.
        raw_data: The presence object.
    """

    def __init__(
        self,
        data: Mapping[str, Any],
        *,
        guild_id: int | None = None,
    ) -> None:
        """Build the payload from a presence object.

        Args:
            data: The presence object.
            guild_id: The guild ID to use when the presence object has none,
                as for presences inside Presence Update Bulk.
        """
        self.user_id: int = int(data["user"]["id"])
        self.guild_id: int | None = _maybe_int(data.get("guild_id")) or guild_id
        self.guild: Guild | None = None
        self.raw_status: str = str(data.get("status", "offline"))
        try:
            self.status: Status = Status(self.raw_status)
        except ValueError:
            self.status = Status.offline
        self.mobile: bool = bool(data.get("mobile", False))
        self.afk: bool = bool(data.get("afk", False))
        custom = data.get("custom_status")
        self.custom_status: CustomStatus | None = (
            CustomStatus.from_data(custom) if isinstance(custom, dict) else None
        )
        self.raw_data: Mapping[str, Any] = data


class _RawThreadEvent:
    def __init__(self, data: Mapping[str, Any]) -> None:
        self.thread_id: int = int(data["id"])
        self.thread_type: int | None = data.get("type")
        self.guild_id: int | None = _maybe_int(data.get("guild_id"))
        self.parent_id: int | None = _maybe_int(data.get("parent_id"))
        self.thread: Channel | None = None
        self.raw_data: Mapping[str, Any] = data


class RawThreadUpdateEvent(_RawThreadEvent):
    """The payload of `on_raw_thread_update`, from a Thread Update event.

    It fires only for threads in cached guilds. `on_thread_update` fires as
    well when the thread was cached before the update; otherwise
    `on_thread_join` fires.

    Attributes:
        thread_id: The ID of the updated thread.
        thread_type: The thread's channel type as a raw integer, or `None`
            when the payload omits it.
        guild_id: The ID of the thread's guild.
        parent_id: The ID of the thread's parent channel, or `None` when the
            payload omits it.
        thread: The updated thread, or `None` when it wasn't cached before the
            update.
        data: The Thread Update payload, the full updated thread channel.
        raw_data: The Thread Update payload (the same object as `data`).
    """

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Build the payload from a Thread Update event.

        Args:
            data: The Thread Update payload.
        """
        super().__init__(data)
        self.data: Mapping[str, Any] = data


class RawThreadDeleteEvent(_RawThreadEvent):
    """The payload of `on_raw_thread_delete`, from a Thread Delete event.

    It also fires for each cached thread of a deleted channel, since Fluxer
    doesn't send a Thread Delete for those. `on_thread_delete` fires as well
    when the thread was cached.

    Attributes:
        thread_id: The ID of the deleted thread.
        thread_type: The thread's channel type as a raw integer, or `None`
            when the payload omits it.
        guild_id: The ID of the thread's guild, or `None` when the payload
            omits it.
        parent_id: The ID of the thread's parent channel, or `None` when the
            payload omits it.
        thread: The deleted thread from the cache, or `None` when it wasn't
            cached.
        raw_data: The Thread Delete payload.
    """

    @classmethod
    def _from_thread(cls, thread: Channel) -> RawThreadDeleteEvent:
        event = cls(
            {
                "id": thread.id,
                "type": thread.type,
                "guild_id": thread.guild_id,
                "parent_id": thread.parent_id,
            }
        )
        event.thread = thread
        return event


class RawThreadMembersUpdate:
    """The payload of `on_raw_thread_member_remove`, from Thread Members Update.

    It fires once for each removed user other than the current user, with the
    same payload each time; `on_thread_member_remove` fires as well when the
    thread member was cached. Only sent for threads in the cache.

    Attributes:
        thread_id: The ID of the thread whose members changed.
        guild_id: The ID of the thread's guild, or `None` when the payload
            omits it.
        member_count: The number of thread members after the change, capped at
            50 by Fluxer. `None` when the payload omits it.
        data: The Thread Members Update payload, with its `added_members` and
            `removed_member_ids` lists.
    """

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Build the payload from a Thread Members Update event.

        Args:
            data: The Thread Members Update payload.
        """
        self.thread_id: int = int(data["id"])
        self.guild_id: int | None = _maybe_int(data.get("guild_id"))
        self.member_count: int | None = data.get("member_count")
        self.data: Mapping[str, Any] = data


__all__ = (
    "RawMessageDeleteEvent",
    "RawBulkMessageDeleteEvent",
    "RawMessageUpdateEvent",
    "RawMemberRemoveEvent",
    "RawTypingEvent",
    "RawPresenceUpdateEvent",
    "RawThreadUpdateEvent",
    "RawThreadDeleteEvent",
    "RawThreadMembersUpdate",
)
