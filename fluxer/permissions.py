"""Channel permission overwrite classes.

`PermissionOverwrite` is for building an overwrite and `ChannelPermissionOverwrite`
is one stored on a channel.

`Permissions` itself lives in `fluxer.enums` and is re-exported here.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
import enum
from typing import Any, TypedDict

from .enums import Permissions


MAX_OVERWRITE_MASK = (1 << 63) - 1
_KNOWN_PERMISSION_MASK = 0
for _permission in Permissions:
    _KNOWN_PERMISSION_MASK |= int(_permission)


class PermissionOverwriteType(enum.IntEnum):
    """What a channel permission overwrite applies to.

    Attributes:
        ROLE: The overwrite applies to everyone with a role. The guild's ID
            targets the ``@everyone`` role.
        MEMBER: The overwrite applies to one guild member.
    """

    ROLE = 0
    MEMBER = 1


class PermissionOverwritePayload(TypedDict):
    """The JSON shape of a permission overwrite in a channel payload.

    Attributes:
        id: The ID of the role or member, as a decimal string.
        type: ``0`` for a role, ``1`` for a member (see `PermissionOverwriteType`).
        allow: The allowed permission bits, as a decimal string.
        deny: The denied permission bits, as a decimal string.
    """

    id: str
    type: int
    allow: str
    deny: str


def _permission_name(name: str) -> str:
    member = Permissions.__members__.get(name.upper())
    if member is None:
        raise ValueError(f"Unknown permission: {name}")
    canonical = member.name
    if canonical is None:
        raise RuntimeError("Fluxer permission is missing its canonical name")
    return canonical.lower()


def _validate_overwrite_value(value: object) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise TypeError("Permission overwrite values must be bool or None")
    return value


def _coerce_mask(value: object, *, name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be an integer permission mask")
    if isinstance(value, str):
        if not value.isdecimal():
            raise ValueError(f"{name} must be an unsigned decimal integer")
        mask = int(value)
    elif isinstance(value, int):
        mask = int(value)
    else:
        raise TypeError(f"{name} must be an integer permission mask")
    if not 0 <= mask <= MAX_OVERWRITE_MASK:
        raise ValueError(f"{name} must be between 0 and {MAX_OVERWRITE_MASK}")
    return mask


class PermissionOverwrite:
    """A set of permission overrides for one role or member in a channel.

    Every permission is an attribute named after the lowercase `Permissions`
    member, such as `send_messages` or `manage_messages`. Each one is `True`
    (explicitly allowed), `False` (explicitly denied) or `None` (not overridden,
    so the role permissions apply). Aliases such as `create_invite` work too and
    map to their canonical name.

    Pass one to `Channel.set_permissions()`; `Channel.overwrites_for()` returns
    one. Iterating yields ``(name, value)`` pairs for every permission, and two
    overwrites are equal when they set the same values.

    Example:
        ```python
        overwrite = fluxer.PermissionOverwrite(send_messages=False)
        overwrite.add_reactions = True
        await channel.set_permissions(role, overwrite=overwrite)
        ```
    """

    __slots__ = ("_values",)

    def __init__(self, **permissions: bool | None) -> None:
        """Create an overwrite.

        Args:
            **permissions: Permission names, such as ``send_messages=False``,
                each set to `True`, `False` or `None`.

        Raises:
            ValueError: A name isn't a Fluxer permission.
            TypeError: A value isn't `True`, `False` or `None`.
        """
        object.__setattr__(self, "_values", {})
        self.update(**permissions)

    def __getattr__(self, name: str) -> bool | None:
        """Return a permission's value: `True`, `False`, or `None` when unset.

        Args:
            name: The lowercase permission name or alias.

        Raises:
            AttributeError: The name isn't a Fluxer permission.
        """
        try:
            canonical = _permission_name(name)
        except ValueError as exc:
            raise AttributeError(name) from exc
        return self._values.get(canonical)

    def __setattr__(self, name: str, value: bool | None) -> None:
        """Set a permission to `True` or `False`, or clear it with `None`.

        Args:
            name: The lowercase permission name or alias.
            value: `True`, `False` or `None`.

        Raises:
            AttributeError: The name isn't a Fluxer permission.
            TypeError: The value isn't `True`, `False` or `None`.
        """
        if name == "_values":
            object.__setattr__(self, name, value)
            return
        try:
            canonical = _permission_name(name)
        except ValueError as exc:
            raise AttributeError(name) from exc
        checked = _validate_overwrite_value(value)
        if checked is None:
            self._values.pop(canonical, None)
        else:
            self._values[canonical] = checked

    def __iter__(self) -> Iterator[tuple[str, bool | None]]:
        """Iterate over every permission, set or not.

        Yields:
            ``(name, value)`` pairs, with the canonical lowercase name and `True`,
            `False` or `None`.
        """
        for permission in Permissions:
            canonical = permission.name
            if canonical is None:
                continue
            name = canonical.lower()
            yield name, self._values.get(name)

    def __eq__(self, other: object) -> bool:
        """Return whether both overwrites set the same permissions to the same values.

        Args:
            other: The object to compare with.
        """
        if not isinstance(other, PermissionOverwrite):
            return NotImplemented
        return self._values == other._values

    def __repr__(self) -> str:
        """Return a debug representation listing only the permissions that are set."""
        values = ", ".join(f"{key}={value!r}" for key, value in self._values.items())
        return f"PermissionOverwrite({values})"

    def update(self, **permissions: bool | None) -> None:
        """Set several permissions at once.

        Every name and value is checked before anything changes.

        Args:
            **permissions: Permission names, such as ``send_messages=True``, each
                set to `True`, `False` or `None` (to clear it).

        Raises:
            ValueError: A name isn't a Fluxer permission.
            TypeError: A value isn't `True`, `False` or `None`.
        """
        validated: list[tuple[str, bool | None]] = []
        for name, value in permissions.items():
            validated.append((_permission_name(name), _validate_overwrite_value(value)))
        for name, value in validated:
            if value is None:
                self._values.pop(name, None)
            else:
                self._values[name] = value

    def pair(self) -> tuple[Permissions, Permissions]:
        """Return the overwrite as allow and deny masks.

        Returns:
            An ``(allow, deny)`` tuple of `Permissions`: the permissions set to
            `True` and the ones set to `False`.
        """
        allow = Permissions(0)
        deny = Permissions(0)
        for name, value in self._values.items():
            permission = Permissions.__members__[name.upper()]
            if value is True:
                allow |= permission
            elif value is False:
                deny |= permission
        return allow, deny

    @classmethod
    def from_pair(
        cls,
        allow: int | str | Permissions,
        deny: int | str | Permissions,
    ) -> PermissionOverwrite:
        """Create an overwrite from allow and deny masks.

        Bits that aren't a known permission are dropped. A bit set in both masks
        counts as allowed.

        Args:
            allow: The allowed permissions, as `Permissions`, an integer or a
                decimal string.
            deny: The denied permissions, in the same forms.

        Returns:
            The new overwrite.

        Raises:
            TypeError: A mask isn't an integer, decimal string or `Permissions`.
            ValueError: A mask is negative, too large, or not a decimal string.
        """
        allow_mask = _coerce_mask(allow, name="allow") & _KNOWN_PERMISSION_MASK
        deny_mask = _coerce_mask(deny, name="deny") & _KNOWN_PERMISSION_MASK
        overwrite = cls()
        for permission in Permissions:
            if allow_mask & permission:
                overwrite._values[permission.name.lower()] = True
            elif deny_mask & permission:
                overwrite._values[permission.name.lower()] = False
        return overwrite

    def is_empty(self) -> bool:
        """Return whether the overwrite sets no permission.

        Returns:
            `True` when every permission is `None`.
        """
        return not self._values


@dataclass(frozen=True, slots=True)
class ChannelPermissionOverwrite:
    """A permission overwrite as stored on a guild channel.

    You get these from `Channel.overwrites`. They are immutable; to change a
    channel's permissions, call `to_overwrite()`, edit the result and pass it to
    `Channel.set_permissions()`.

    Attributes:
        id: The ID of the role or member the overwrite applies to.
        type: Whether `id` is a role or a member.
        allow: The permissions explicitly allowed.
        deny: The permissions explicitly denied.
    """

    id: int
    type: PermissionOverwriteType
    allow: Permissions
    deny: Permissions

    def __post_init__(self) -> None:
        """Validate and normalise the fields.

        Raises:
            TypeError: The ID or either mask has an unsupported type.
            ValueError: The ID isn't positive, the type isn't a known
                `PermissionOverwriteType`, or a mask is out of range.
        """
        if isinstance(self.id, bool):
            raise TypeError("Overwrite id must be an integer snowflake")
        if self.id <= 0:
            raise ValueError("Overwrite id must be a positive integer snowflake")
        if isinstance(self.type, bool):
            raise TypeError("Overwrite type must be ROLE or MEMBER")
        object.__setattr__(self, "id", int(self.id))
        object.__setattr__(self, "type", PermissionOverwriteType(self.type))
        object.__setattr__(
            self, "allow", Permissions(_coerce_mask(self.allow, name="allow"))
        )
        object.__setattr__(
            self, "deny", Permissions(_coerce_mask(self.deny, name="deny"))
        )

    @classmethod
    def from_data(cls, data: Mapping[str, object]) -> ChannelPermissionOverwrite:
        """Build an overwrite from a channel payload's overwrite object.

        Args:
            data: The overwrite object, with ``id``, ``type``, ``allow`` and
                ``deny``. A missing ``allow`` or ``deny`` counts as ``0``.

        Returns:
            The parsed overwrite.

        Raises:
            TypeError: A field has the wrong type.
            ValueError: A field isn't a valid value.
        """
        raw_id = data["id"]
        if isinstance(raw_id, bool) or not isinstance(raw_id, (int, str)):
            raise TypeError("Overwrite id must be an integer snowflake")
        if isinstance(raw_id, str) and not raw_id.isdecimal():
            raise ValueError("Overwrite id must be an unsigned decimal integer")
        raw_type = data["type"]
        if isinstance(raw_type, bool) or not isinstance(raw_type, (int, str)):
            raise TypeError("Overwrite type must be an integer")
        if isinstance(raw_type, str) and not raw_type.isdecimal():
            raise ValueError("Overwrite type must be an unsigned decimal integer")
        allow_value = data.get("allow")
        deny_value = data.get("deny")
        return cls(
            id=int(raw_id),
            type=PermissionOverwriteType(int(raw_type)),
            allow=Permissions(
                _coerce_mask(0 if allow_value is None else allow_value, name="allow")
            ),
            deny=Permissions(
                _coerce_mask(0 if deny_value is None else deny_value, name="deny")
            ),
        )

    def to_overwrite(self) -> PermissionOverwrite:
        """Convert to an editable `PermissionOverwrite`.

        Returns:
            A `PermissionOverwrite` with the same allowed and denied permissions.
        """
        return PermissionOverwrite.from_pair(self.allow, self.deny)

    def to_dict(self) -> PermissionOverwritePayload:
        """Convert to the JSON shape Fluxer uses in channel payloads.

        Returns:
            A dict with ``id``, ``type``, ``allow`` and ``deny``, the masks as
            decimal strings.
        """
        return {
            "id": str(self.id),
            "type": int(self.type),
            "allow": str(int(self.allow)),
            "deny": str(int(self.deny)),
        }


def parse_permission_overwrite(
    data: Mapping[str, object],
) -> PermissionOverwritePayload:
    """Validate and normalise one overwrite object from a channel payload.

    Args:
        data: The overwrite object, with ``id``, ``type``, ``allow`` and ``deny``.

    Returns:
        The overwrite with ``id`` and the masks as decimal strings and ``type`` as
        an integer.

    Raises:
        TypeError: A field has the wrong type.
        ValueError: A field isn't a valid value.
    """
    return ChannelPermissionOverwrite.from_data(data).to_dict()


def _effective_permissions(
    guild: dict[str, Any],
    member: dict[str, Any],
    roles: list[dict[str, Any]],
    user_id: int,
    channel: dict[str, Any] | None = None,
) -> Permissions:
    """Compute a member's permissions from raw guild, member, role and channel dicts.

    Applies roles, then the ``@everyone``, role and member channel overwrites in
    that order. The guild owner and administrators get every bit.
    """
    guild_id = int(guild["id"])
    role_ids = {int(role_id) for role_id in member.get("roles", [])}
    mask = 0
    for role in roles:
        if int(role["id"]) == guild_id or int(role["id"]) in role_ids:
            mask |= int(role.get("permissions", 0))
    if user_id == int(guild["owner_id"]) or mask & Permissions.ADMINISTRATOR:
        return Permissions((1 << 64) - 1)
    if channel is None:
        return Permissions(mask)
    overwrites = channel.get("permission_overwrites", [])
    everyone = next(
        (
            item
            for item in overwrites
            if int(item["id"]) == guild_id
            and int(item["type"]) == PermissionOverwriteType.ROLE
        ),
        None,
    )
    if everyone is not None:
        mask = (mask & ~int(everyone.get("deny") or 0)) | int(
            everyone.get("allow") or 0
        )
    allow = deny = 0
    for item in overwrites:
        if (
            int(item["type"]) == PermissionOverwriteType.ROLE
            and int(item["id"]) in role_ids
            and int(item["id"]) != guild_id
        ):
            allow |= int(item.get("allow") or 0)
            deny |= int(item.get("deny") or 0)
    mask = (mask & ~deny) | allow
    individual = next(
        (
            item
            for item in overwrites
            if int(item["type"]) == PermissionOverwriteType.MEMBER
            and int(item["id"]) == user_id
        ),
        None,
    )
    if individual is not None:
        mask = (mask & ~int(individual.get("deny") or 0)) | int(
            individual.get("allow") or 0
        )
    return Permissions(mask)


__all__ = (
    "ChannelPermissionOverwrite",
    "PermissionOverwrite",
    "PermissionOverwritePayload",
    "PermissionOverwriteType",
    "Permissions",
)
