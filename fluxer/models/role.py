"""The `Role` model for guild roles."""

from __future__ import annotations

from .._model_factory import _snapshot

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..utils import snowflake_to_datetime
from .._types import UNSET, UnsetType

if TYPE_CHECKING:
    from ..http import HTTPClient


@dataclass(slots=True)
class Role:
    """A role in a guild.

    You get these from `Guild.roles`, `GuildMember.roles` or `Guild.fetch_roles()`;
    don't create them yourself. Roles compare equal and hash by ID, and sort by
    hierarchy: by `position`, then older roles above newer ones, with `@everyone`
    lowest. Comparing roles from different guilds raises `ValueError`.
    `str(role)` returns the role name.

    Attributes:
        id: The role ID. The `@everyone` role has the same ID as its guild.
        name: The role name (1 to 100 characters).
        color: The role colour as an RGB integer (0 to 16777215). `0` means no
            colour.
        hoist: Whether the role's members show as their own group in the member
            list.
        position: The rank of the role in the hierarchy; a larger value ranks
            higher. `@everyone` is always at position 0.
        permissions: The permission bit mask the role grants, as an integer.
        managed: Whether the role is managed by an integration. Fluxer's role
            payload has no such field, so this is normally `False`.
        mentionable: Whether members without the `MENTION_EVERYONE` permission
            can mention the role.
        hoist_position: The position of the role's group in the member list, or
            `None` when the group follows `position`.
        unicode_emoji: The Unicode emoji used as the role icon, or `None`.
        guild_id: The ID of the guild the role belongs to, or `None` if it
            wasn't known when the role was built.
    """

    id: int
    name: str
    color: int = 0  # RGB color value
    hoist: bool = False  # Whether role is displayed separately in member list
    position: int = 0  # Position in role hierarchy
    permissions: int = 0  # Permission bitfield
    managed: bool = False  # Whether role is managed by an integration
    mentionable: bool = False  # Whether role can be mentioned

    hoist_position: int | None = None
    unicode_emoji: str | None = None

    # Guild reference
    guild_id: int | None = None

    # Back-reference (set after construction)
    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        guild_id: int | None = None,
    ) -> Role:
        """Build a role from a Fluxer role payload.

        Args:
            data: The role payload.
            http: The HTTP client used for API calls on the role.
            guild_id: The owning guild's ID, for payloads that don't include it.

        Returns:
            The parsed role.
        """
        return cls(
            id=int(data["id"]),
            name=data.get("name", ""),
            color=data.get("color", 0),
            hoist=data.get("hoist", False),
            hoist_position=data.get("hoist_position"),
            unicode_emoji=data.get("unicode_emoji"),
            position=data.get("position", 0),
            permissions=int(data.get("permissions", 0)),
            managed=data.get("managed", False),
            mentionable=data.get("mentionable", False),
            guild_id=guild_id
            or (int(data["guild_id"]) if data.get("guild_id") else None),
            _http=http,
        )

    @property
    def created_at(self) -> datetime:
        """When the role was created, in UTC, derived from its ID."""
        return snowflake_to_datetime(self.id)

    @property
    def mention(self) -> str:
        """The string that mentions this role, such as ``<@&123>``."""
        return f"<@&{self.id}>"

    @property
    def is_default(self) -> bool:
        """Whether this is the guild's `@everyone` role.

        `False` when `guild_id` is unknown.
        """
        return self.guild_id == self.id if self.guild_id else False

    async def edit(
        self,
        *,
        name: str | None = None,
        permissions: int | None = None,
        color: int | None = None,
        hoist: bool | None = None,
        mentionable: bool | None = None,
        hoist_position: int | None | UnsetType = UNSET,
        reason: str | None = None,
    ) -> Role:
        """Edit this role.

        You need the `MANAGE_ROLES` permission and must outrank the role. Only the
        arguments you pass are changed. This object is not updated in place; use the
        returned role.

        Args:
            name: The new role name.
            permissions: The new permission bit mask.
            color: The new colour as an RGB integer.
            hoist: Whether the role's members show as their own group.
            mentionable: Whether members can mention the role.
            hoist_position: The new member-list group position. Pass `None` to make
                the group follow `position` again; omit it to leave it unchanged.
            reason: The reason shown in the audit log.

        Returns:
            The updated role.

        Raises:
            RuntimeError: The role has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to edit this role.
            NotFound: The role or guild no longer exists.
            HTTPException: Editing the role failed.

        Note:
            On the `@everyone` role only the colour and permissions can change.
        """
        if not self._http or not self.guild_id:
            raise RuntimeError("Cannot edit role without HTTPClient and guild_id")

        extra: dict[str, Any] = {}
        if not isinstance(hoist_position, UnsetType):
            extra["hoist_position"] = hoist_position
        data = await self._http.modify_guild_role(
            self.guild_id,
            self.id,
            name=name,
            permissions=permissions,
            color=color,
            hoist=hoist,
            mentionable=mentionable,
            reason=reason,
            **extra,
        )
        return _snapshot(Role.from_data, data, self._http, self.guild_id)

    async def delete(self, *, reason: str | None = None) -> None:
        """Delete this role and remove it from every member who has it.

        You need the `MANAGE_ROLES` permission and must outrank the role.

        Args:
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The role has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to delete this role.
            NotFound: The role or guild no longer exists.
            HTTPException: Deleting the role failed, for example because it is the
                `@everyone` role.
        """
        if not self._http or not self.guild_id:
            raise RuntimeError("Cannot delete role without HTTPClient and guild_id")

        await self._http.delete_guild_role(self.guild_id, self.id, reason=reason)

    def __str__(self) -> str:
        """Return the role name."""
        return self.name

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is a role with the same ID."""
        return isinstance(other, Role) and self.id == other.id

    def __hash__(self) -> int:
        """Return a hash of the role ID."""
        return hash(self.id)

    def __lt__(self, other: object) -> bool:
        """Return whether this role ranks below `other` in the hierarchy.

        Raises:
            ValueError: The roles belong to different guilds.
        """
        if not isinstance(other, Role):
            return NotImplemented
        if self.guild_id != other.guild_id:
            raise ValueError("Cannot compare roles from different guilds")
        if self.id == other.id:
            return False
        if self.is_default:
            return True
        if other.is_default:
            return False
        return (self.position, -self.id) < (other.position, -other.id)


__all__ = ("Role",)
