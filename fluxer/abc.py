"""Structural protocols for type hints, such as `Snowflake`.

Any object with the right attributes satisfies these protocols; nothing has to
inherit from them. They only promise an `id`.
"""

from __future__ import annotations

from typing import Protocol


class Snowflake(Protocol):
    """An object with a snowflake ID.

    Any model with an integer `id` attribute matches, including
    [Object][fluxer.Object]. Use it in type hints for parameters that only
    need an ID.

    Attributes:
        id: The snowflake ID.
    """

    id: int


class User(Snowflake, Protocol):
    """A user-like object.

    This protocol requires only an `id`; it does not promise profile fields
    such as `name`.

    Attributes:
        id: The snowflake ID.
    """

    pass


class PrivateChannel(Snowflake, Protocol):
    """A private (DM or group DM) channel.

    This protocol requires only an `id`.

    Attributes:
        id: The snowflake ID.
    """

    pass


class GuildChannel(Snowflake, Protocol):
    """A channel that belongs to a guild.

    This protocol requires only an `id`.

    Attributes:
        id: The snowflake ID.
    """

    pass


class Messageable(Snowflake, Protocol):
    """Something messages can be sent to, such as a channel or user.

    This protocol requires only an `id`; it does not declare `send()`.

    Attributes:
        id: The snowflake ID.
    """

    pass


class Connectable(Snowflake, Protocol):
    """Something a voice connection can join, such as a voice channel.

    This protocol requires only an `id`.

    Attributes:
        id: The snowflake ID.
    """

    pass


__all__ = (
    "Snowflake",
    "User",
    "PrivateChannel",
    "GuildChannel",
    "Messageable",
    "Connectable",
)
