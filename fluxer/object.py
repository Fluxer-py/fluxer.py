"""The `Object` class, a stand-in for any Fluxer model when only its ID is known."""

from __future__ import annotations

from datetime import datetime

from .utils import snowflake_to_datetime


class Object:
    """A bare snowflake ID that can stand in for a real model.

    Use it where an API takes a model but only reads its ID, such as when the
    real object isn't cached. Two `Object`s compare equal when their IDs match.

    Attributes:
        id: The snowflake ID this object represents.
    """

    id: int

    def __init__(self, id: int | str) -> None:
        """Create an object for a snowflake ID.

        Args:
            id: The snowflake ID, as an `int` or a numeric string.

        Raises:
            TypeError: `id` can't be converted to an integer.
        """
        try:
            self.id = int(id)
        except ValueError:
            raise TypeError("id parameter must be convertible to int") from None

    @property
    def created_at(self) -> datetime:
        """When the snowflake was created, in UTC.

        Decoded from the ID, so it needs no API call.
        """
        return snowflake_to_datetime(self.id)

    def __repr__(self) -> str:
        """Return a representation showing the ID."""
        return f"<Object id={self.id}>"

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is an `Object` with the same ID.

        Args:
            other: The value to compare with.
        """
        return isinstance(other, Object) and other.id == self.id

    def __hash__(self) -> int:
        """Return a hash derived from the ID."""
        return self.id >> 22


__all__ = ("Object",)
