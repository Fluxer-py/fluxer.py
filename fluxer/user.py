"""Re-exports `User` and the user profile model.

`ClientUser` and `BaseUser` are aliases of `User`, and `Profile` is an alias of
`UserProfile`: equivalent names, kept so ported code still imports.
"""

from __future__ import annotations

from .models.profile import UserProfile as Profile
from .models.user import User

ClientUser = User
BaseUser = User

__all__ = ("User", "ClientUser", "BaseUser", "Profile")
