"""Internal helper types: the `UNSET` sentinel and small payload TypedDicts.

`UNSET` tells an omitted argument apart from an explicit `None`, which is sent as
JSON ``null``. Nothing here is public API.
"""

from __future__ import annotations

from typing import Any, TypedDict

__all__: tuple[str, ...] = ()


class UnsetType:
    """Type of the `UNSET` sentinel, which marks an argument as not given.

    `UNSET` is falsy, so check for it with `isinstance(value, UnsetType)` or
    `value is UNSET` rather than truthiness when `None` is also meaningful.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        """Return ``"UNSET"``."""
        return "UNSET"

    def __bool__(self) -> bool:
        """Return `False`, so `UNSET` is falsy."""
        return False


UNSET = UnsetType()


class PinPage(TypedDict):
    """One page of a channel's pinned messages, as returned by the pins route.

    Attributes:
        items: The pins on this page, each a dict with ``message`` and
            ``pinned_at``.
        has_more: Whether older pins remain after this page.
    """

    items: list[dict[str, Any]]
    has_more: bool


class UploadFile(TypedDict):
    """One file for a multipart upload.

    Attributes:
        filename: The name the file is uploaded under.
        data: The file content.
    """

    filename: str
    data: bytes


def optional_id(value: Any) -> int | None:
    """Convert an optional ID from a payload to an integer.

    Unlike a truthiness check, ``0`` stays ``0`` instead of becoming `None`.

    Args:
        value: The ID as an integer or decimal string, or `None`.

    Returns:
        The ID as an `int`, or `None` when `value` is `None`.
    """
    return None if value is None else int(value)
