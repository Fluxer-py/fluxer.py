"""Presence sub-objects of Fluxer Presence Update events, such as custom statuses."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..utils import _try_parse_time as parse_time


@dataclass(slots=True)
class CustomStatus:
    """A user's custom status: a short text with an optional emoji.

    You get this from `GuildMember.custom_status` and
    `RawPresenceUpdateEvent.custom_status`.

    Attributes:
        text: The status text, or `None` when the status is only an emoji.
        expires_at: When the custom status expires, in UTC, or `None` when it
            doesn't expire.
        emoji_id: The ID of the custom emoji, or `None` for a Unicode emoji or
            no emoji.
        emoji_name: The Unicode emoji, or the custom emoji's name. `None` when
            there is no emoji.
        emoji_animated: Whether the custom emoji is animated.
    """

    text: str | None = None
    expires_at: datetime | None = None
    emoji_id: int | None = None
    emoji_name: str | None = None
    emoji_animated: bool = False

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> CustomStatus:
        """Build a custom status from a Fluxer custom status object.

        Args:
            data: The custom status object.

        Returns:
            The parsed custom status.
        """
        emoji_id = data.get("emoji_id")
        return cls(
            text=data.get("text"),
            expires_at=parse_time(data.get("expires_at")),
            emoji_id=int(emoji_id) if emoji_id is not None else None,
            emoji_name=data.get("emoji_name"),
            emoji_animated=bool(data.get("emoji_animated", False)),
        )


__all__ = ("CustomStatus",)
