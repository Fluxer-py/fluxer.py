"""Command cooldowns and concurrency limits, tracked per bucket in the bot process."""

from __future__ import annotations

import asyncio
import time
from enum import Enum
from typing import Any

from .errors import MaxConcurrencyReached


class BucketType(Enum):
    """How cooldowns and concurrency limits group invocations into buckets.

    Each bucket is tracked separately. These limits are local to the bot and have
    nothing to do with Fluxer's HTTP rate limits.

    Attributes:
        default: One bucket shared by every invocation.
        user: One bucket per author.
        guild: One bucket per guild. Every direct message shares a single bucket.
        channel: One bucket per channel.
        member: One bucket per author in each guild. Direct messages are grouped by
            author.
    """

    default = 0
    user = 1
    guild = 2
    channel = 3
    member = 4

    def get_key(self, message: Any) -> Any:
        """Return the bucket key for a message.

        Args:
            message: The message that invoked the command.

        Returns:
            The key identifying the message's bucket: an ID, a `(guild_id, author_id)`
            tuple for `member`, or `None` for `default`.
        """
        if self is BucketType.user:
            return getattr(getattr(message, "author", None), "id", None)
        if self is BucketType.guild:
            return getattr(message, "guild_id", None)
        if self is BucketType.channel:
            return getattr(message, "channel_id", None)
        if self is BucketType.member:
            return (
                getattr(message, "guild_id", None),
                getattr(getattr(message, "author", None), "id", None),
            )
        return None


class Cooldown:
    """A token-bucket cooldown that allows `rate` uses every `per` seconds.

    The window starts with the first use after the bucket was full. You normally get
    these from `cooldown()` rather than creating them yourself.

    Attributes:
        rate: The number of uses allowed in each window.
        per: The length of the window, in seconds.
        type: The `BucketType` this cooldown is grouped by.
    """

    rate: int
    per: float

    def __init__(
        self, rate: int, per: float, type: BucketType = BucketType.default
    ) -> None:
        """Create a cooldown.

        Args:
            rate: The number of uses allowed in each window.
            per: The length of the window, in seconds.
            type: How invocations are grouped into buckets.
        """
        self.rate = int(rate)
        self.per = float(per)
        self.type: BucketType = type
        self._tokens = self.rate
        self._window = 0.0
        self._last = 0.0

    def copy(self) -> "Cooldown":
        """Return a new cooldown with the same settings and a full bucket.

        Returns:
            The new `Cooldown`.
        """
        return Cooldown(self.rate, self.per, self.type)

    def get_tokens(self, current: float | None = None) -> int:
        """Return how many uses are left in the current window.

        Args:
            current: The time to check, as a Unix timestamp. Defaults to now.

        Returns:
            The remaining uses; `rate` once the window has expired.
        """
        current = current or time.time()
        if current > self._window + self.per:
            return self.rate
        return self._tokens

    def get_retry_after(self, current: float | None = None) -> float:
        """Return how long until the cooldown allows another use.

        Args:
            current: The time to check, as a Unix timestamp. Defaults to now.

        Returns:
            The wait in seconds, or `0.0` if a use is available now.
        """
        current = current or time.time()
        tokens = self.get_tokens(current)
        if tokens == 0:
            return max(self.per - (current - self._window), 0.0)
        return 0.0

    def update_rate_limit(self, current: float | None = None) -> float | None:
        """Use one token, if one is available.

        Args:
            current: The time of the use, as a Unix timestamp. Defaults to now.

        Returns:
            `None` if the use was allowed, otherwise the seconds to wait before
            retrying.
        """
        current = current or time.time()
        self._last = current
        self._tokens = self.get_tokens(current)
        if self._tokens == self.rate:
            self._window = current
        if self._tokens == 0:
            return self.get_retry_after(current)
        self._tokens -= 1
        return None

    def reset(self) -> None:
        """Refill the bucket so all `rate` uses are available again."""
        self._tokens = self.rate
        self._last = 0.0


class CooldownMapping:
    """The per-bucket `Cooldown` objects for one command.

    It holds a template cooldown and creates a copy for each new bucket key the first
    time it's seen.
    """

    def __init__(self, original: Cooldown | None) -> None:
        """Create a mapping from a template cooldown.

        Args:
            original: The template cooldown, or `None` for a command without a
                cooldown.
        """
        self._cooldown = original
        self._cache: dict[Any, Cooldown] = {}

    @classmethod
    def from_cooldown(
        cls, rate: int, per: float, type: BucketType
    ) -> "CooldownMapping":
        """Create a mapping from cooldown settings.

        Args:
            rate: The number of uses allowed in each window.
            per: The length of the window, in seconds.
            type: How invocations are grouped into buckets.

        Returns:
            The new `CooldownMapping`.
        """
        return cls(Cooldown(rate, per, type))

    def copy(self) -> "CooldownMapping":
        """Return a new mapping with the same template and no tracked buckets.

        Returns:
            The new `CooldownMapping`.
        """
        return CooldownMapping(self._cooldown.copy() if self._cooldown else None)

    def get_bucket(self, message: Any, current: float | None = None) -> Cooldown | None:
        """Return the cooldown bucket for a message, creating it if needed.

        Args:
            message: The message that invoked the command.
            current: Accepted for compatibility and ignored.

        Returns:
            The message's `Cooldown`, or `None` if the mapping has no cooldown.
        """
        if self._cooldown is None:
            return None
        key = self._cooldown.type.get_key(message)
        if key not in self._cache:
            self._cache[key] = self._cooldown.copy()
        return self._cache[key]

    def update_rate_limit(
        self, message: Any, current: float | None = None
    ) -> float | None:
        """Use one token from the message's bucket.

        Args:
            message: The message that invoked the command.
            current: The time of the use, as a Unix timestamp. Defaults to now.

        Returns:
            `None` if the use was allowed or there is no cooldown, otherwise the seconds
            to wait before retrying.
        """
        bucket = self.get_bucket(message, current)
        return None if bucket is None else bucket.update_rate_limit(current)


class MaxConcurrency:
    """A limit on how many invocations of a command may run at once in each bucket.

    You normally get these from `max_concurrency()` rather than creating them
    yourself.

    Attributes:
        number: The most invocations that may run at once in one bucket.
        per: The `BucketType` invocations are grouped by.
        wait: Whether a new invocation waits for a free slot. When `False` it fails
            with `MaxConcurrencyReached` instead.
    """

    def __init__(
        self, number: int, per: BucketType = BucketType.default, *, wait: bool = False
    ) -> None:
        """Create a concurrency limit.

        Args:
            number: The most invocations that may run at once in one bucket.
            per: How invocations are grouped into buckets.
            wait: Whether to wait for a free slot instead of raising
                `MaxConcurrencyReached`.
        """
        self.number: int = number
        self.per: BucketType = per
        self.wait: bool = wait
        self._mapping: dict[Any, asyncio.Semaphore] = {}

    def copy(self) -> "MaxConcurrency":
        """Return a new limit with the same settings and no running invocations.

        Returns:
            The new `MaxConcurrency`.
        """
        return MaxConcurrency(self.number, self.per, wait=self.wait)

    def get_key(self, message: Any) -> Any:
        """Return the bucket key for a message.

        Args:
            message: The message that invoked the command.

        Returns:
            The key identifying the message's bucket.
        """
        return self.per.get_key(message)

    async def acquire(self, message: Any) -> None:
        """Take a slot in the message's bucket.

        Args:
            message: The message that invoked the command.

        Raises:
            MaxConcurrencyReached: All slots are taken and `wait` is `False`.
        """
        key = self.get_key(message)
        sem = self._mapping.setdefault(key, asyncio.Semaphore(self.number))
        if not self.wait and sem.locked():
            raise MaxConcurrencyReached("Maximum concurrency reached")
        await sem.acquire()

    async def release(self, message: Any) -> None:
        """Free a slot in the message's bucket.

        Args:
            message: The message that invoked the command.
        """
        key = self.get_key(message)
        sem = self._mapping.get(key)
        if sem is not None:
            sem.release()


__all__ = ("BucketType", "Cooldown", "CooldownMapping", "MaxConcurrency")
