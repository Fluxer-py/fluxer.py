"""Re-exports `Role` and a `RoleTags` placeholder for import compatibility."""

from __future__ import annotations

from .models.role import Role


class RoleTags:
    """Empty placeholder kept so imports of `RoleTags` keep working.

    Fluxer roles have no tags (bot, integration or subscription roles), so this
    class has no fields and the library never returns one.
    """

    pass


__all__ = ("Role", "RoleTags")
