"""Mixins that give ID-based models equality and hashing."""

from __future__ import annotations


class EqualityComparable:
    """Mixin that makes two instances equal when they share a class and an ID.

    Attributes:
        id: The snowflake ID compared by `==`.
    """

    id: int

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is the same class and has the same ID.

        Args:
            other: The value to compare with.
        """
        return isinstance(other, self.__class__) and other.id == self.id


class Hashable(EqualityComparable):
    """Mixin that adds ID-based hashing on top of `EqualityComparable`.

    Attributes:
        id: The snowflake ID used for equality and hashing.
    """

    def __hash__(self) -> int:
        """Return a hash derived from the ID."""
        return self.id >> 22


__all__ = ("EqualityComparable", "Hashable")
