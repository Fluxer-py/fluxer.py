"""Re-exports `Channel` and the forum models, plus per-type aliases.

Fluxer models every channel kind on the single `Channel` class, so `TextChannel`,
`VoiceChannel`, `CategoryChannel`, `DMChannel`, `GroupChannel`, `Thread` and
`ForumChannel` are all aliases of `Channel`. Check `Channel.type` to tell them apart.
"""

from __future__ import annotations

from .enums import ChannelType
from .models.channel import Channel
from .models.forum import ForumTag, ThreadWithMessage

TextChannel = Channel
VoiceChannel = Channel
CategoryChannel = Channel
DMChannel = Channel
GroupChannel = Channel
Thread = Channel
ForumChannel = Channel


def _channel_factory(channel_type: int) -> tuple[type[Channel], ChannelType | int]:
    try:
        return Channel, ChannelType(channel_type)
    except ValueError:
        return Channel, channel_type


__all__ = (
    "Channel",
    "TextChannel",
    "VoiceChannel",
    "CategoryChannel",
    "DMChannel",
    "GroupChannel",
    "Thread",
    "ForumChannel",
    "ForumTag",
    "ThreadWithMessage",
)
