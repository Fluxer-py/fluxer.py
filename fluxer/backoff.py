"""`ExponentialBackoff`, a delay calculator for spacing out your own retries."""

from __future__ import annotations

import random


class ExponentialBackoff:
    """Exponential backoff with random jitter, for spacing out retries.

    Each call to `delay()` doubles the upper bound of the wait, up to
    ``base * 2**10`` seconds, and returns a random delay between 0 and that bound.
    Call `reset()` after a success to start again from the smallest bound.

    Example:
        ```python
        backoff = ExponentialBackoff()
        while True:
            try:
                await connect()
                backoff.reset()
            except OSError:
                await asyncio.sleep(backoff.delay())
        ```
    """

    def __init__(self, base: int = 1, *, integral: bool = False) -> None:
        """Create a backoff.

        Args:
            base: The delay scale in seconds; the n-th delay is at most
                ``base * 2**n``. Defaults to ``1``.
            integral: Whether to return whole seconds (`int`) instead of `float`.
        """
        self._base = base
        self._exp = 0
        self._max = 10
        self._integral = integral

    def delay(self) -> int | float:
        """Return the next delay and grow the window for the one after.

        Returns:
            A random number of seconds between 0 and the current bound
            (exclusive), as an `int` when `integral` was set.
        """
        self._exp = min(self._exp + 1, self._max)
        upper = self._base * 2**self._exp
        if self._integral:
            return random.randrange(0, int(upper))
        return random.random() * upper

    def reset(self) -> None:
        """Reset the delay window to its smallest size."""
        self._exp = 0


__all__ = ("ExponentialBackoff",)
