"""The `StringView` cursor that splits message text into command arguments."""

from __future__ import annotations

import re

from .errors import ExpectedClosingQuoteError, InvalidEndOfQuotedStringError


class StringView:
    """A cursor over message text that reads command arguments one at a time.

    The command system creates one per message and stores it as `Context.view`. Words
    are split on whitespace; an argument starting with `"` or `'` runs until the
    matching closing quote, and a backslash escapes the next character inside quotes.

    Attributes:
        buffer: The full text being parsed.
        index: The current zero-based position in `buffer`.
        previous: The position before the last read, restored by `undo()`.
    """

    def __init__(self, buffer: str) -> None:
        """Create a view positioned at the start of `buffer`.

        Args:
            buffer: The text to parse, usually the message content.
        """
        self.buffer: str = buffer
        self.index: int = 0
        self.previous: int = 0

    @property
    def current(self) -> str | None:
        """The character at the current position, or `None` at the end of the text."""
        return None if self.eof else self.buffer[self.index]

    @property
    def eof(self) -> bool:
        """Whether the cursor has reached the end of the text."""
        return self.index >= len(self.buffer)

    def undo(self) -> None:
        """Move the cursor back to where it was before the last read."""
        self.index = self.previous

    def skip_ws(self) -> bool:
        """Advance past any whitespace at the current position.

        Returns:
            `True` if at least one whitespace character was skipped.
        """
        pos = self.index
        while not self.eof and self.buffer[self.index].isspace():
            self.index += 1
        return self.index > pos

    def skip_string(self, string: str) -> bool:
        """Consume `string` if the text continues with it at the current position.

        Args:
            string: The literal text to match.

        Returns:
            `True` if `string` matched and was consumed, `False` otherwise.
        """
        if self.buffer.startswith(string, self.index):
            self.previous = self.index
            self.index += len(string)
            return True
        return False

    def read_rest(self) -> str:
        """Consume everything from the current position to the end of the text.

        Returns:
            The rest of the text, unstripped.
        """
        result = self.buffer[self.index :]
        self.previous = self.index
        self.index = len(self.buffer)
        return result

    def get_word(self) -> str:
        """Skip leading whitespace and consume the next whitespace-delimited word.

        Returns:
            The word, or an empty string at the end of the text.
        """
        self.skip_ws()
        self.previous = self.index
        while not self.eof and not self.buffer[self.index].isspace():
            self.index += 1
        return self.buffer[self.previous : self.index]

    def get_quoted_word(self) -> str:
        """Consume the next argument, honouring quotes.

        If the argument starts with `"` or `'`, everything up to the matching closing
        quote is returned without the quotes, with backslash escapes resolved.
        Otherwise this behaves like `get_word()`.

        Returns:
            The argument text, or an empty string at the end of the text.

        Raises:
            ExpectedClosingQuoteError: The closing quote is missing.
            InvalidEndOfQuotedStringError: The closing quote is followed directly by
                a non-whitespace character.
        """
        self.skip_ws()
        if self.eof:
            return ""
        quote = self.buffer[self.index]
        if quote not in {'"', "'"}:
            return self.get_word()
        self.previous = self.index
        self.index += 1
        escaped = False
        out: list[str] = []
        closed = False
        while not self.eof:
            ch = self.buffer[self.index]
            self.index += 1
            if escaped:
                out.append(ch)
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                closed = True
                break
            else:
                out.append(ch)
        if not closed:
            raise ExpectedClosingQuoteError(quote)
        if not self.eof and not self.buffer[self.index].isspace():
            raise InvalidEndOfQuotedStringError(self.buffer[self.index])
        return "".join(out)

    def find_prefix(self, prefixes: str | list[str] | tuple[str, ...]) -> str | None:
        """Find which of `prefixes` the text starts with.

        Longer prefixes are tried first. The cursor is not moved.

        Args:
            prefixes: One prefix or a sequence of prefixes to try.

        Returns:
            The matching prefix, or `None` if the text starts with none of them.
        """
        if isinstance(prefixes, str):
            prefixes = (prefixes,)
        for prefix in sorted(prefixes, key=len, reverse=True):
            if self.buffer.startswith(prefix):
                return prefix
        return None


MENTION_RE = re.compile(r"^<@!?(\d+)>\s*")


__all__ = ("StringView",)
