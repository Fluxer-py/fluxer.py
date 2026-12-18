"""The `Emoji` model for guild custom emojis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..asset import Asset, _AssetBacked
from .user import User

if TYPE_CHECKING:
    from ..http import HTTPClient


@dataclass(slots=True)
class Emoji(_AssetBacked):
    """A custom emoji owned by a guild.

    You get these from `Guild.emojis` or `Guild.fetch_emojis()`; don't create
    them yourself. `str(emoji)` gives the text that renders the emoji in a
    message, such as ``<:name:123>`` or ``<a:name:123>``.

    Attributes:
        id: The emoji's ID.
        name: The emoji's name (2-32 characters).
        animated: Whether the emoji image is animated.
        guild_id: The ID of the guild that owns the emoji, or `None` when it
            isn't known.
        roles: Role IDs the emoji is limited to. Fluxer emojis have no role
            restrictions, so this is normally empty; kept for compatibility.
        managed: Whether an integration manages the emoji. Not a Fluxer field;
            `False` unless the payload carries it.
        available: Whether the emoji can be used. Not a Fluxer field; `True`
            unless the payload carries it.
        user: The account that uploaded the emoji. Fluxer only sends it when
            listing a guild's emojis, so it is usually `None` elsewhere.
    """

    id: int
    name: str
    animated: bool = False
    guild_id: int | None = None
    roles: list[int] = field(default_factory=list)
    managed: bool = False
    available: bool = True

    user: User | None = None

    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        guild_id: int | None = None,
    ) -> Emoji:
        """Build an emoji from an API payload.

        Args:
            data: The emoji payload.
            http: The HTTP client to bind, or `None` for an unbound emoji.
            guild_id: The owning guild's ID; takes priority over `guild_id` in the
                payload.

        Returns:
            The parsed emoji.
        """
        return cls(
            id=int(data["id"]),
            name=data.get("name", ""),
            animated=data.get("animated", False),
            guild_id=guild_id
            or (int(data["guild_id"]) if data.get("guild_id") else None),
            roles=[int(role_id) for role_id in data.get("roles", [])],
            managed=data.get("managed", False),
            available=data.get("available", True),
            user=User.from_data(data["user"], http)
            if data.get("user") is not None
            else None,
            _http=http,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Delete this emoji from its guild.

        The uploader needs `CREATE_EXPRESSIONS`; anyone else needs
        `MANAGE_EXPRESSIONS`.

        Args:
            reason: The reason shown in the guild's audit log.

        Raises:
            RuntimeError: The emoji has no HTTP client or no `guild_id`.
            Forbidden: You don't have permission to delete the emoji.
            NotFound: The emoji doesn't exist.
            HTTPException: Deleting the emoji failed.
        """
        if not self._http:
            raise RuntimeError("Cannot delete emoji without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot delete emoji without guild_id")

        await self._http.delete_guild_emoji(self.guild_id, self.id, reason=reason)

    @property
    def asset(self) -> Asset:
        """The emoji image as an `Asset`.

        For animated emojis the asset requests the animated image.
        """
        return Asset._from_emoji(self._http, self.id, self.animated)

    @property
    def url(self) -> str:
        """The URL of the emoji image."""
        return self.asset.url

    def _require_asset(self) -> Asset:
        return self.asset

    def __str__(self) -> str:
        """Return the message markup for the emoji, such as ``<:name:123>``."""
        return f"<{'a' if self.animated else ''}:{self.name}:{self.id}>"


__all__ = ("Emoji",)
