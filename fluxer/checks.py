"""Command checks that take Fluxer role names, IDs and `Permissions` values.

They wrap the checks in `fluxer.ext.commands`.
"""

from __future__ import annotations

from typing import Any, Callable

from .enums import Permissions
from .ext.commands.core import has_permissions, has_role as _has_role


def has_role(
    name: str | None = None, id: int | str | None = None
) -> Callable[[Any], Any]:
    """Add a check that the command author has a specific guild role.

    Pass exactly one of `name` or `id`. The check fetches the author's member and
    the guild's roles over HTTP each time it runs, and fails in DMs.

    Args:
        name: The exact, case-sensitive role name to look for.
        id: The role's ID, as an integer or a decimal string.

    Returns:
        A decorator that adds the check to a command.

    Raises:
        ValueError: Both or neither of `name` and `id` were given.
    """
    if (name is None) == (id is None):
        raise ValueError("Specify exactly one of name or id")
    return _has_role(int(id) if id is not None else str(name))


def has_permission(permission: Permissions) -> Callable[[Any], Any]:
    """Add a check that the command author has every permission in a mask.

    Combine flags with `|`, e.g. `Permissions.KICK_MEMBERS | Permissions.BAN_MEMBERS`.
    The check uses the author's effective permissions in the invoking channel,
    including channel overwrites, and works like
    `commands.has_permissions(kick_members=True, ...)`. It fails in DMs and raises
    `MissingPermissions` when a permission is missing.

    Args:
        permission: The permission, or combined permissions, the author must have.

    Returns:
        A decorator that adds the check to a command.

    Raises:
        TypeError: `permission` is not a `Permissions` value.
        ValueError: `permission` contains bits that are not a known permission.
    """
    if not isinstance(permission, Permissions):
        raise TypeError("permission must be a Permissions value")
    known_mask = sum(int(flag) for flag in Permissions)
    if int(permission) & ~known_mask:
        raise ValueError("permission contains unknown bits")
    flags = {
        str(flag.name).lower(): True
        for flag in Permissions
        if flag.value and flag.value & (flag.value - 1) == 0 and permission & flag
    }
    return has_permissions(**flags)


__all__ = ("has_role", "has_permission")
