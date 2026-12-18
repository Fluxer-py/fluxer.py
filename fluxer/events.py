"""Typed wrappers for Fluxer gateway events, delivered to `on_fluxer_event`.

Gateway events that have no equivalent, and some modeled ones, are also
dispatched as `on_fluxer_event(event)`. The event is a `RawFluxerEvent`, or one of
its subclasses for a known family of Fluxer events, holding the event name and its
unmodified payload.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class RawFluxerEvent:
    """A Fluxer gateway event passed to `on_fluxer_event`.

    Events of a known family arrive as one of the subclasses in this module, so
    you can tell them apart with `isinstance`; any other event arrives as a
    plain `RawFluxerEvent`. The payload isn't parsed into models.

    Example:
        ```python
        @client.event
        async def on_fluxer_event(event):
            if isinstance(event, fluxer.events.RelationshipEvent):
                print(event.name, event.data)
        ```

    Attributes:
        name: The gateway event name, such as `"RELATIONSHIP_ADD"`.
        data: The event payload exactly as Fluxer sent it, usually a `dict`.
    """

    name: str
    data: Any


@dataclass(slots=True)
class SavedMessageEvent(RawFluxerEvent):
    """A Saved Message Create or Saved Message Delete event.

    Sent when the current user saves or unsaves a message. Has the same `name`
    and `data` fields as `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class FavoriteMemeEvent(RawFluxerEvent):
    """A Favorite Meme Create, Update or Delete event.

    Sent when the current user saves, changes or deletes a favorite meme. Has
    the same `name` and `data` fields as `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class RelationshipEvent(RawFluxerEvent):
    """A Relationship Add, Update or Remove event.

    Sent when one of the current user's relationships (friends, blocks, friend
    requests) changes. Has the same `name` and `data` fields as
    `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class UserSettingsEvent(RawFluxerEvent):
    """An event about the current user's account.

    Covers every `USER_*` event (such as User Update, User Settings Update,
    User Guild Settings Update and User Note Update), Auth Session Change and
    WebAuthn Credentials Update. Has the same `name` and `data` fields as
    `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class GuildMemberListUpdateEvent(RawFluxerEvent):
    """A Guild Member List Update event, for a subscribed member list.

    Has the same `name` and `data` fields as `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class ChannelUpdateBulkEvent(RawFluxerEvent):
    """A Channel Update Bulk event, sent when one operation changes several channels.

    fluxer.py also applies each channel update to the cache and fires the usual
    channel update events. Has the same `name` and `data` fields as
    `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class GuildRoleUpdateBulkEvent(RawFluxerEvent):
    """A Guild Role Update Bulk event, sent when several roles change at once.

    Has the same `name` and `data` fields as `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class EntranceSoundPlayEvent(RawFluxerEvent):
    """An Entrance Sound Play event.

    Sent when a participant's entrance sound plays in a voice channel. Has the
    same `name` and `data` fields as `RawFluxerEvent`.
    """

    pass


@dataclass(slots=True)
class RecentMentionDeleteEvent(RawFluxerEvent):
    """A Recent Mention Delete event.

    Sent when the current user removes a message from their recent mentions.
    Has the same `name` and `data` fields as `RawFluxerEvent`.
    """

    pass


def fluxer_event_from_dispatch(name: str, data: Any) -> RawFluxerEvent:
    """Wrap a gateway dispatch in the matching `RawFluxerEvent` subclass.

    Args:
        name: The gateway event name, such as `"SAVED_MESSAGE_CREATE"`.
        data: The event payload.

    Returns:
        The event wrapped in the subclass for its family, or a plain
        `RawFluxerEvent` when no subclass matches.
    """
    if name.startswith("SAVED_MESSAGE_"):
        return SavedMessageEvent(name, data)
    if name.startswith("FAVORITE_MEME_"):
        return FavoriteMemeEvent(name, data)
    if name.startswith("RELATIONSHIP_"):
        return RelationshipEvent(name, data)
    if name.startswith("USER_") or name in {
        "AUTH_SESSION_CHANGE",
        "WEBAUTHN_CREDENTIALS_UPDATE",
    }:
        return UserSettingsEvent(name, data)
    if name == "GUILD_MEMBER_LIST_UPDATE":
        return GuildMemberListUpdateEvent(name, data)
    if name == "CHANNEL_UPDATE_BULK":
        return ChannelUpdateBulkEvent(name, data)
    if name == "GUILD_ROLE_UPDATE_BULK":
        return GuildRoleUpdateBulkEvent(name, data)
    if name == "ENTRANCE_SOUND_PLAY":
        return EntranceSoundPlayEvent(name, data)
    if name == "RECENT_MENTION_DELETE":
        return RecentMentionDeleteEvent(name, data)
    return RawFluxerEvent(name, data)


__all__ = (
    "RawFluxerEvent",
    "SavedMessageEvent",
    "FavoriteMemeEvent",
    "RelationshipEvent",
    "UserSettingsEvent",
    "GuildMemberListUpdateEvent",
    "ChannelUpdateBulkEvent",
    "GuildRoleUpdateBulkEvent",
    "EntranceSoundPlayEvent",
    "RecentMentionDeleteEvent",
    "fluxer_event_from_dispatch",
)
