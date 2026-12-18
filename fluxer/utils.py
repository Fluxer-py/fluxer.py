"""Helper functions for snowflakes, times, Markdown, mentions and extensions.

Covers snowflake and time conversion, Markdown and mention escaping, timestamp
formatting and extension discovery.
"""

from __future__ import annotations

import os
import pkgutil
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any, Literal

from ._logging import setup_logging
from ._logging import stream_supports_colour as stream_supports_colour
from .models.embed import Embed

# Fluxer snowflakes use the 2015-01-01T00:00:00Z epoch.
FLUXER_EPOCH = 1420070400000


def snowflake_to_datetime(snowflake: str | int) -> datetime:
    """Convert a Fluxer snowflake to its UTC creation time.

    The timestamp is stored in the bits above the low 22 bits, in milliseconds
    since the Fluxer epoch (2015-01-01T00:00:00Z, `FLUXER_EPOCH`).

    Args:
        snowflake: The snowflake ID, as an integer or decimal string.

    Returns:
        A timezone-aware UTC datetime.
    """
    timestamp_ms = (int(snowflake) >> 22) + FLUXER_EPOCH
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)


def datetime_to_snowflake(dt: datetime) -> int:
    """Build the lowest snowflake for a point in time.

    Useful as a `before`/`after` bound when paginating history by time.

    Args:
        dt: The time to encode. Naive datetimes are treated as local time.

    Returns:
        A snowflake with all worker, process, and sequence bits cleared.
    """
    timestamp_ms = int(dt.timestamp() * 1000)
    snowflake = (timestamp_ms - FLUXER_EPOCH) << 22
    return snowflake


def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime.

    Use this instead of `datetime.utcnow()`, which returns a naive datetime.

    Returns:
        The current time, with `tzinfo` set to UTC.
    """
    return datetime.now(timezone.utc)


def parse_time(timestamp: str | None) -> datetime | None:
    """Parse an ISO 8601 timestamp from a Fluxer payload into an aware datetime.

    Fluxer writes UTC timestamps with a ``Z`` suffix, which
    `datetime.fromisoformat` can't read before Python 3.11. Timestamps without an
    offset are taken as UTC.

    Args:
        timestamp: The ISO 8601 string, or `None`.

    Returns:
        The timezone-aware datetime, or `None` when `timestamp` is `None` or empty.

    Raises:
        ValueError: `timestamp` isn't a valid ISO 8601 string.
    """
    if not timestamp:
        return None
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _try_parse_time(timestamp: Any) -> datetime | None:
    """Parse a gateway timestamp, returning None instead of raising on bad input."""
    try:
        return parse_time(timestamp)
    except (AttributeError, TypeError, ValueError):
        return None


_MARKDOWN_ESCAPE_SUBREGEX = "|".join(
    rf"\{c}(?=([\s\S]*((?<!\{c})\{c})))" for c in ("*", "`", "_", "~", "|")
)

_MARKDOWN_ESCAPE_COMMON = r"^>(?:>>)?\s|\[.+\]\(.+\)"

_MARKDOWN_ESCAPE_REGEX = re.compile(
    rf"(?P<markdown>{_MARKDOWN_ESCAPE_SUBREGEX}|{_MARKDOWN_ESCAPE_COMMON})",
    re.MULTILINE,
)

_URL_REGEX = r"(?P<url><[^: >]+:\/[^ >]+>|(?:https?|steam):\/\/[^\s<]+[^<.,:;\"\'\]\s])"

_MARKDOWN_STOCK_REGEX = rf"(?P<markdown>[_\\~|\*`]|{_MARKDOWN_ESCAPE_COMMON})"


def remove_markdown(text: str, *, ignore_links: bool = True) -> str:
    """Remove Markdown formatting characters from text.

    Strips ``*``, ``_``, ``~``, ``|``, backticks and backslashes, block quote
    markers and masked links.

    Args:
        text: The text to clean.
        ignore_links: Whether to leave URLs untouched, so underscores and other
            characters inside them survive. Defaults to `True`.

    Returns:
        The text without Markdown characters.

    Note:
        This is pattern-based, not a Markdown parser, so it can also remove
        characters that were meant literally.
    """

    def replacement(match: re.Match[str]) -> str:
        groupdict = match.groupdict()
        return groupdict.get("url", "")

    regex = _MARKDOWN_STOCK_REGEX
    if ignore_links:
        regex = f"(?:{_URL_REGEX}|{regex})"
    return re.sub(regex, replacement, text, flags=re.MULTILINE)


def escape_markdown(
    text: str, *, as_needed: bool = False, ignore_links: bool = True
) -> str:
    """Escape Markdown formatting characters so text displays literally.

    Args:
        text: The text to escape.
        as_needed: Whether to escape only characters that would actually format
            something, such as a ``*`` that has a closing ``*``. When `False`
            (the default), every formatting character is escaped.
        ignore_links: Whether to leave URLs unescaped. Only used when `as_needed`
            is `False`. Defaults to `True`.

    Returns:
        The text with formatting characters backslash-escaped.
    """
    if not as_needed:

        def replacement(match: re.Match[str]) -> str:
            groupdict = match.groupdict()
            is_url = groupdict.get("url")
            if is_url:
                return is_url
            return "\\" + groupdict["markdown"]

        regex = _MARKDOWN_STOCK_REGEX
        if ignore_links:
            regex = f"(?:{_URL_REGEX}|{regex})"
        return re.sub(regex, replacement, text, flags=re.MULTILINE)
    else:
        text = re.sub(r"\\", r"\\\\", text)
        return _MARKDOWN_ESCAPE_REGEX.sub(r"\\\1", text)


TimestampStyle = Literal["t", "T", "d", "D", "f", "F", "s", "S", "R"]
"""The styles `format_dt()` accepts for timestamp markup.

``t``/``T`` short/long time, ``d``/``D`` short/long date, ``f``/``F`` short/long
date and time, ``s``/``S`` short/long numeric date and time, and ``R`` relative
time (such as "in 5 minutes").
"""


def format_dt(dt: datetime | float, /, style: TimestampStyle = "f") -> str:
    """Format a time as ``<t:...>`` markup that each reader sees in their locale.

    Args:
        dt: A datetime, or a Unix timestamp in seconds. Naive datetimes are
            treated as local time.
        style: How the client renders it: ``t``/``T`` short/long time,
            ``d``/``D`` short/long date, ``f``/``F`` short/long date and time,
            ``s``/``S`` short/long numeric date and time, ``R`` relative time
            (such as "in 5 minutes"). Defaults to ``f``.

    Returns:
        The markup, such as ``<t:1700000000:R>``.

    Example:
        ```python
        from fluxer.utils import format_dt, utcnow

        await channel.send(f"Started {format_dt(utcnow(), style='R')}")
        ```
    """
    if isinstance(dt, datetime):
        dt = dt.timestamp()
    return f"<t:{int(dt)}:{style}>"


def search_directory(path: str) -> Iterator[str]:
    """Yield the dotted names of all modules in a directory, recursively.

    The names can be passed to `Bot.load_extension()`. For example, with a
    ``cogs/`` folder holding ``admin.py`` this yields ``"cogs.admin"``.

    Args:
        path: The directory, relative to (and inside) the current working
            directory.

    Yields:
        Module names such as ``"cogs.admin"``; packages are searched recursively.

    Raises:
        ValueError: The path is outside the working directory, doesn't exist, or
            isn't a directory.
    """
    relpath = os.path.relpath(path)  # relative and normalized
    if ".." in relpath:
        msg = "Modules outside the cwd require a package to be specified"
        raise ValueError(msg)

    abspath = os.path.abspath(path)
    if not os.path.exists(relpath):
        msg = f"Provided path '{abspath}' does not exist"
        raise ValueError(msg)
    if not os.path.isdir(relpath):
        msg = f"Provided path '{abspath}' is not a directory"
        raise ValueError(msg)

    prefix = relpath.replace(os.sep, ".")
    if prefix in ("", "."):
        prefix = ""
    else:
        prefix += "."

    for _, name, ispkg in pkgutil.iter_modules([path]):
        if ispkg:
            yield from search_directory(os.path.join(path, name))
        else:
            yield prefix + name


def process_embed_args(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Turn the ``embed``/``embeds`` keyword arguments into request payload dicts.

    A non-`None` ``embed`` is popped and replaces ``embeds`` with a one-item list.
    Every `Embed` in ``embeds`` is converted to a dict; dicts are kept as they are.

    Args:
        kwargs: The message keyword arguments. Modified in place.

    Returns:
        The same `kwargs` dict.

    Note:
        Fields that Fluxer only sends back, and doesn't accept on input, are left
        out of the request dicts.
    """
    # Handle singular 'embed' parameter
    if "embed" in kwargs:
        embed = kwargs.pop("embed")
        if embed is not None:
            # Convert Embed object to dict
            if isinstance(embed, Embed):
                kwargs["embeds"] = [embed._to_request_dict()]
            else:
                # Assume it's already a dict
                kwargs["embeds"] = [embed]

    # Handle plural 'embeds' parameter - convert any Embed objects to dicts
    if "embeds" in kwargs and kwargs["embeds"] is not None:
        kwargs["embeds"] = [
            e._to_request_dict() if isinstance(e, Embed) else e
            for e in kwargs["embeds"]
        ]

    return kwargs


def escape_mentions(text: str) -> str:
    """Break ``@everyone``, ``@here``, user and role mentions so they don't notify.

    A zero-width space is inserted after the ``@``. Channel mentions are left
    alone. To control notifications without changing the text, use
    `AllowedMentions` instead.

    Args:
        text: The text to escape.

    Returns:
        The text with those mentions broken.
    """
    return re.sub(r"@(everyone|here|[!&]?[0-9]{17,20})", "@\u200b\\1", text)


__all__ = (
    "snowflake_to_datetime",
    "datetime_to_snowflake",
    "utcnow",
    "parse_time",
    "setup_logging",
    "remove_markdown",
    "escape_markdown",
    "format_dt",
    "search_directory",
    "process_embed_args",
    "escape_mentions",
    "FLUXER_EPOCH",
    "TimestampStyle",
)
