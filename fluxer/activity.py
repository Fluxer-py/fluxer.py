"""Activity classes for presence updates.

Fluxer presence only carries a custom status, so `CustomActivity` is the only class
you can publish. The others are equivalent names, kept so ported code still
imports; passing them to `change_presence()` raises `ValueError`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class BaseActivity:
    """Base class of every activity type.

    Only `CustomActivity` can be published through Fluxer presence.

    Attributes:
        name: The activity's text, such as the custom status text, or `None`.
        type: The activity type number: ``0`` playing, ``1`` streaming, ``4``
            custom status.
    """

    name: str | None = None
    type: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert the activity to a dict.

        Returns:
            A dict with ``name`` and ``type``, plus any subclass fields (such as
            ``url``) that are not `None`.
        """
        payload: dict[str, Any] = {"name": self.name, "type": self.type}
        for key, value in self._extra_payload().items():
            if value is not None:
                payload[key] = value
        return payload

    def _extra_payload(self) -> dict[str, Any]:
        return {}


class Activity(BaseActivity):
    """A generic activity, kept for compatibility.

    Fluxer can't publish rich activities, so this can't be passed to
    `change_presence()`. Use `CustomActivity` or a plain string instead.
    """

    pass


class Game(BaseActivity):
    """A "playing" activity, kept for compatibility.

    Fluxer can't publish it; `change_presence()` raises `ValueError` if you pass
    one. Use `CustomActivity` or a plain string instead.
    """

    def __init__(self, name: str) -> None:
        """Create a playing activity.

        Args:
            name: The name of the game.
        """
        super().__init__(name=name, type=0)


class Streaming(BaseActivity):
    """A streaming activity, kept for compatibility.

    Fluxer can't publish it; `change_presence()` raises `ValueError` if you pass
    one. Use `CustomActivity` or a plain string instead.

    Attributes:
        url: The stream's URL.
    """

    def __init__(self, *, name: str, url: str) -> None:
        """Create a streaming activity.

        Args:
            name: The stream's name.
            url: The stream's URL.
        """
        super().__init__(name=name, type=1)
        self.url: str = url

    def _extra_payload(self) -> dict[str, Any]:
        return {"url": self.url}


class CustomActivity(BaseActivity):
    """A custom status, the one activity Fluxer presence supports.

    `name` holds the status text. Pass one to `Client.change_presence(activity=...)`
    to set your custom status (a plain string works too). `GuildMember.activity`
    returns one built from the member's custom status, with `type` set to ``4``.
    """

    pass


class Spotify(BaseActivity):
    """A listening activity, kept for compatibility.

    Fluxer has no such activity and can't publish it; `change_presence()` raises
    `ValueError` if you pass one.
    """

    pass


def create_activity(data: dict[str, Any] | None) -> BaseActivity | None:
    """Build an `Activity` from a dict with ``name`` and ``type`` keys.

    Args:
        data: The activity dict, or `None`. A missing ``type`` defaults to ``0``.

    Returns:
        An `Activity` holding the name and type, or `None` when `data` is `None`.
    """
    if data is None:
        return None
    return Activity(name=data.get("name"), type=data.get("type", 0))


__all__ = (
    "BaseActivity",
    "Activity",
    "Game",
    "Streaming",
    "CustomActivity",
    "Spotify",
    "create_activity",
)
