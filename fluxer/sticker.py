"""The `Sticker` model for guild stickers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .asset import Asset, _AssetBacked
from .models.user import User

if TYPE_CHECKING:
    from .http import HTTPClient


@dataclass(slots=True)
class Sticker(_AssetBacked):
    """A sticker that a guild stores for its members to send with messages.

    You get these from `Guild.stickers`, `Guild.fetch_stickers()` or
    `Guild.clone_sticker()`; don't create them yourself.

    Attributes:
        id: The sticker's ID.
        name: The sticker's name (2-30 characters).
        guild_id: The ID of the guild that owns the sticker, or `None` when the
            payload didn't say.
        description: The sticker's description, or an empty string when it has
            none.
        raw_data: The payload the sticker was built from, kept for fields this
            model doesn't parse. Hidden from `repr()`.
        tags: The sticker's tags (at most 10).
        animated: Whether the sticker image is animated.
        nsfw: Whether the payload marks the sticker as explicit. `False` when the
            field is missing.
        user: The account that uploaded the sticker. Fluxer only sends it when
            listing a guild's stickers, so it is usually `None` elsewhere.
    """

    id: int
    name: str
    guild_id: int | None = None
    description: str = ""
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)
    tags: list[str] = field(default_factory=list)
    animated: bool = False
    nsfw: bool = False
    user: User | None = None
    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        guild_id: int | None = None,
    ) -> Sticker:
        """Build a sticker from an API payload.

        Args:
            data: The sticker payload.
            http: The HTTP client to bind, or `None` for an unbound sticker.
            guild_id: The owning guild's ID; overrides `guild_id` in the payload.

        Returns:
            The parsed sticker.
        """
        return cls(
            id=int(data["id"]),
            name=data.get("name", ""),
            guild_id=guild_id
            if guild_id is not None
            else (int(data["guild_id"]) if data.get("guild_id") is not None else None),
            description=data.get("description", ""),
            tags=list(data.get("tags", [])),
            animated=data.get("animated", False),
            nsfw=data.get("nsfw", False),
            user=User.from_data(data["user"], http)
            if data.get("user") is not None
            else None,
            raw_data=dict(data),
            _http=http,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Delete this sticker from its guild.

        The uploader needs `CREATE_EXPRESSIONS`; anyone else needs
        `MANAGE_EXPRESSIONS`.

        Args:
            reason: The reason shown in the guild's audit log.

        Raises:
            RuntimeError: The sticker has no HTTP client or no `guild_id`.
            Forbidden: You don't have permission to delete the sticker.
            NotFound: The sticker doesn't exist.
            HTTPException: Deleting the sticker failed.
        """
        if self._http is None or self.guild_id is None:
            raise RuntimeError("Sticker is not bound to a guild HTTP client")
        await self._http.delete_guild_sticker(self.guild_id, self.id, reason=reason)

    @property
    def asset(self) -> Asset:
        """The sticker image as an `Asset`.

        For animated stickers the asset requests the animated image.
        """
        return Asset._from_sticker(self._http, self.id, self.animated)

    @property
    def url(self) -> str:
        """The URL of the sticker image."""
        return self.asset.url

    def _require_asset(self) -> Asset:
        return self.asset

    def __str__(self) -> str:
        """Return the sticker's name."""
        return self.name


__all__ = ("Sticker",)
