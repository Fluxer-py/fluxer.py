"""The `Colour` class (also exported as `Color`) for embed and role colours."""

from __future__ import annotations


class Colour:
    """A 24-bit RGB colour, as used for embed and role colours.

    `Color` is an alias of this class. Compare colours with `==`, turn one into its
    integer with `int(colour)` and into a ``#rrggbb`` string with `str(colour)`.

    Attributes:
        value: The packed colour as an integer, from ``0x000000`` to ``0xFFFFFF``.
    """

    value: int

    __slots__ = ("value",)

    def __init__(self, value: int = 0) -> None:
        """Create a colour from its packed integer value.

        Args:
            value: The packed RGB value, from ``0x000000`` to ``0xFFFFFF``.
                Defaults to ``0`` (black).

        Raises:
            ValueError: `value` is outside that range.
        """
        if not 0 <= int(value) <= 0xFFFFFF:
            raise ValueError("colour value must be between 0x000000 and 0xFFFFFF")
        self.value = int(value)

    @classmethod
    def default(cls) -> "Colour":
        """Create a colour with a value of ``0``.

        Returns:
            A black `Colour`.
        """
        return cls(0)

    @classmethod
    def from_rgb(cls, r: int, g: int, b: int) -> "Colour":
        """Create a colour from its red, green and blue components.

        Args:
            r: The red component, from 0 to 255.
            g: The green component, from 0 to 255.
            b: The blue component, from 0 to 255.

        Returns:
            The packed `Colour`.

        Raises:
            ValueError: The packed value is outside ``0x000000`` to ``0xFFFFFF``.
        """
        return cls((r << 16) + (g << 8) + b)

    @classmethod
    def from_str(cls, value: str) -> "Colour":
        """Create a colour from a string.

        Accepted formats are ``#rrggbb``, ``0xrrggbb``, a bare hex number such as
        ``ff0000``, and ``rgb(r, g, b)``. Surrounding whitespace is ignored.

        Args:
            value: The string to parse.

        Returns:
            The parsed `Colour`.

        Raises:
            ValueError: The string isn't in one of the accepted formats, or the
                colour is out of range.
        """
        value = value.strip()
        if value.startswith("#"):
            value = value[1:]
        elif value.lower().startswith("0x"):
            value = value[2:]
        elif value.lower().startswith("rgb(") and value.endswith(")"):
            parts = [int(part.strip()) for part in value[4:-1].split(",")]
            if len(parts) != 3:
                raise ValueError("rgb() requires three components")
            return cls.from_rgb(*parts)
        return cls(int(value, 16))

    @property
    def r(self) -> int:
        """The red component, from 0 to 255."""
        return (self.value >> 16) & 0xFF

    @property
    def g(self) -> int:
        """The green component, from 0 to 255."""
        return (self.value >> 8) & 0xFF

    @property
    def b(self) -> int:
        """The blue component, from 0 to 255."""
        return self.value & 0xFF

    def to_rgb(self) -> tuple[int, int, int]:
        """Return the colour as a tuple of components.

        Returns:
            A ``(red, green, blue)`` tuple, each from 0 to 255.
        """
        return self.r, self.g, self.b

    def __int__(self) -> int:
        """Return the packed integer value."""
        return self.value

    def __str__(self) -> str:
        """Return the colour as a ``#rrggbb`` hex string."""
        return f"#{self.value:06x}"

    def __repr__(self) -> str:
        """Return a debug representation showing the hex value."""
        return f"<Colour value=0x{self.value:06x}>"

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is a `Colour` with the same value.

        Args:
            other: The object to compare with.
        """
        return isinstance(other, Colour) and other.value == self.value


Color = Colour


__all__ = ("Colour", "Color")
