"""Background task loops: the `loop` decorator and the `Loop` it returns."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger(__name__)


def _require_coroutine(func: Any, what: str) -> None:
    if not inspect.iscoroutinefunction(func):
        raise TypeError(f"The {what} must be a coroutine function")


class Loop:
    """A background task that calls a coroutine repeatedly at a fixed interval.

    Create one with the `loop()` decorator rather than directly. When the decorated
    function is defined in a class (such as a cog), reading it through an instance
    gives a `Loop` bound to that instance, which receives it as the first
    argument. The bound loop is stored on the instance, so `self.task.start()` and
    `self.task.cancel()` act on the same loop.

    An exception raised by an iteration goes to the `error()` handler. Without
    one, it is logged on the `fluxer.ext.tasks` logger.

    The loop awaits the coroutine, then sleeps for `seconds + minutes * 60 +
    hours * 3600` before the next iteration. The delay is measured from the end of one
    iteration to the start of the next, not on a fixed clock.

    Attributes:
        coro: The coroutine function called on every iteration.
        reconnect: Whether the loop keeps running after the coroutine raises an
            exception. When `False` the first exception ends the loop.
        count: The number of iterations to run before stopping, or `None` to run
            until stopped.
        seconds: The seconds part of the interval between iterations.
        minutes: The minutes part of the interval between iterations.
        hours: The hours part of the interval between iterations.
    """

    def __init__(
        self,
        coro: Callable[..., Awaitable[Any]],
        seconds: float,
        hours: float,
        minutes: float,
        count: int | None,
        reconnect: bool,
        loop: Any = None,
    ) -> None:
        """Create a loop around `coro`.

        Args:
            coro: The coroutine function to call on every iteration.
            seconds: Seconds added to the delay between iterations.
            hours: Hours added to the delay between iterations.
            minutes: Minutes added to the delay between iterations.
            count: The number of iterations to run, or `None` for no limit.
            reconnect: Whether to keep looping after the coroutine raises.
            loop: Accepted for compatibility and ignored; the loop always runs on the
                running asyncio event loop.

        Raises:
            TypeError: `coro` is not a coroutine function.
            ValueError: `count` is 0 or less, or the interval is negative.
        """
        _require_coroutine(coro, "loop function")
        if count is not None and count <= 0:
            raise ValueError("count must be greater than 0 or None")
        self.coro: Callable[..., Awaitable[Any]] = coro
        self.reconnect: bool = reconnect
        self.count: int | None = count
        self._task: asyncio.Task[Any] | None = None
        self._before_loop: Callable[..., Awaitable[Any]] | None = None
        self._after_loop: Callable[..., Awaitable[Any]] | None = None
        self._error: Callable[[Exception], Awaitable[Any]] | None = None
        self._current_loop = 0
        self._has_failed = False
        self._injected: Any | None = None
        self._attribute: str = coro.__name__
        self.change_interval(seconds=seconds, minutes=minutes, hours=hours)

    def __set_name__(self, owner: type[Any], name: str) -> None:
        """Remember the attribute name the loop is assigned to in a class body.

        Args:
            owner: The class the loop is defined in.
            name: The attribute name.
        """
        self._attribute = name

    def __get__(self, obj: Any, objtype: type[Any]) -> "Loop":
        """Return the loop bound to `obj`, or the loop itself on the class.

        The first read through an instance creates the bound loop and stores it on
        the instance under the same name, so later reads return that same object.

        Args:
            obj: The instance the loop is accessed through, or `None`.
            objtype: The class the loop is accessed through.

        Returns:
            The bound loop.
        """
        if obj is None:
            return self
        bound = type(self)(
            self.coro,
            self.seconds,
            self.hours,
            self.minutes,
            self.count,
            self.reconnect,
        )
        bound._before_loop = self._before_loop
        bound._after_loop = self._after_loop
        bound._error = self._error
        bound._injected = obj
        bound._attribute = self._attribute
        try:
            setattr(obj, self._attribute, bound)
        except AttributeError:
            # An instance without a __dict__ (__slots__) can't keep it; it then
            # gets a new bound loop on every read.
            pass
        return bound

    @property
    def current_loop(self) -> int:
        """The number of iterations completed so far, starting at 0."""
        return self._current_loop

    async def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Call the wrapped coroutine once, outside the loop.

        Args:
            *args: Positional arguments passed to the coroutine.
            **kwargs: Keyword arguments passed to the coroutine.

        Returns:
            Whatever the coroutine returns.
        """
        injected = getattr(self, "_injected", None)
        if injected is not None:
            return await self.coro(injected, *args, **kwargs)
        return await self.coro(*args, **kwargs)

    async def _call_hook(self, hook: Callable[..., Awaitable[Any]], *args: Any) -> Any:
        injected = getattr(self, "_injected", None)
        if injected is not None:
            return await hook(injected, *args)
        return await hook(*args)

    async def _loop(self, *args: Any, **kwargs: Any) -> None:
        try:
            if self._before_loop:
                await self._call_hook(self._before_loop)
            while self.count is None or self._current_loop < self.count:
                try:
                    await self(*args, **kwargs)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self._has_failed = True
                    if self._error:
                        await self._call_hook(self._error, exc)
                    else:
                        log.error(
                            "Unhandled exception in task loop %r",
                            self.coro.__qualname__,
                            exc_info=exc,
                        )
                    if not self.reconnect:
                        raise
                self._current_loop += 1
                await asyncio.sleep(
                    self.seconds + self.minutes * 60 + self.hours * 3600
                )
        finally:
            if self._after_loop:
                await self._call_hook(self._after_loop)

    def start(self, *args: Any, **kwargs: Any) -> asyncio.Task[Any]:
        """Start the loop in a new asyncio task.

        The `before_loop` hook runs first, and the `after_loop` hook runs when the loop
        ends for any reason.

        Args:
            *args: Positional arguments passed to the coroutine on every iteration.
            **kwargs: Keyword arguments passed to the coroutine on every iteration.

        Returns:
            The asyncio task running the loop.

        Raises:
            RuntimeError: The loop is already running.
        """
        if self._task and not self._task.done():
            raise RuntimeError("Task is already launched")
        self._current_loop = 0
        self._has_failed = False
        self._task = asyncio.create_task(self._loop(*args, **kwargs))
        return self._task

    def stop(self) -> None:
        """Stop the loop by cancelling its task.

        Same as `cancel()`: the current iteration is interrupted rather than allowed to
        finish.
        """
        self.cancel()

    def cancel(self) -> None:
        """Cancel the loop's task, if it was started."""
        if self._task:
            self._task.cancel()

    def restart(self, *args: Any, **kwargs: Any) -> None:
        """Cancel the loop and start it again once the cancellation has finished.

        The new run starts after the current task has stopped and `after_loop` has
        run. If the loop isn't running, it is started straight away.

        Args:
            *args: Positional arguments passed to the coroutine on every iteration.
            **kwargs: Keyword arguments passed to the coroutine on every iteration.
        """
        task = self._task
        if task is None or task.done():
            self.start(*args, **kwargs)
            return

        def start_again(_finished: asyncio.Task[Any]) -> None:
            if not self.is_running():
                self.start(*args, **kwargs)

        task.add_done_callback(start_again)
        task.cancel()

    def get_task(self) -> asyncio.Task[Any] | None:
        """Return the asyncio task created by the last `start()`.

        Returns:
            The task, or `None` if the loop was never started. The task may already be
            finished.
        """
        return self._task

    def is_running(self) -> bool:
        """Check whether the loop's task has been started and isn't finished yet.

        Returns:
            `True` if the loop is running.
        """
        return self._task is not None and not self._task.done()

    def failed(self) -> bool:
        """Check whether any iteration has raised an exception.

        This is set on the first exception, even if `reconnect` lets the loop go on,
        and cleared when the loop is started again.

        Returns:
            `True` if an iteration has failed.
        """
        return self._has_failed

    def before_loop(
        self, coro: Callable[..., Awaitable[Any]]
    ) -> Callable[..., Awaitable[Any]]:
        """Register a coroutine to run once before the first iteration.

        Use it as a decorator, for example to wait for `Client.wait_until_ready()`.

        Args:
            coro: The coroutine function to run. It takes no arguments other than the
                bound instance, if any.

        Returns:
            `coro`, unchanged.

        Raises:
            TypeError: `coro` is not a coroutine function.
        """
        _require_coroutine(coro, "before_loop hook")
        self._before_loop = coro
        return coro

    def after_loop(
        self, coro: Callable[..., Awaitable[Any]]
    ) -> Callable[..., Awaitable[Any]]:
        """Register a coroutine to run once after the loop ends.

        It runs whether the loop finished its `count`, was cancelled or stopped because
        of an exception.

        Args:
            coro: The coroutine function to run. It takes no arguments other than the
                bound instance, if any.

        Returns:
            `coro`, unchanged.

        Raises:
            TypeError: `coro` is not a coroutine function.
        """
        _require_coroutine(coro, "after_loop hook")
        self._after_loop = coro
        return coro

    def error(
        self, coro: Callable[[Exception], Awaitable[Any]]
    ) -> Callable[[Exception], Awaitable[Any]]:
        """Register a coroutine to handle exceptions raised by an iteration.

        Use it as a decorator. The handler receives the exception (after the bound
        instance, if any) and replaces the default logging. Afterwards the loop
        continues if `reconnect` is `True`; otherwise the exception is re-raised and
        the loop ends.

        Args:
            coro: The coroutine function that handles the exception.

        Returns:
            `coro`, unchanged.

        Raises:
            TypeError: `coro` is not a coroutine function.
        """
        _require_coroutine(coro, "error handler")
        self._error = coro
        return coro

    def change_interval(
        self, *, seconds: float = 0, minutes: float = 0, hours: float = 0
    ) -> None:
        """Change the delay between iterations.

        The new interval applies from the next sleep onwards. The parts are added
        together, so `change_interval(minutes=1, seconds=30)` means 90 seconds.

        Args:
            seconds: The seconds part of the new interval.
            minutes: The minutes part of the new interval.
            hours: The hours part of the new interval.

        Raises:
            ValueError: The total interval is negative.
        """
        if seconds + minutes * 60 + hours * 3600 < 0:
            raise ValueError("The loop interval can't be negative")
        self.seconds: float = seconds
        self.minutes: float = minutes
        self.hours: float = hours


def loop(
    *,
    seconds: float = 0,
    minutes: float = 0,
    hours: float = 0,
    count: int | None = None,
    reconnect: bool = True,
    loop: Any = None,
) -> Callable[[Callable[..., Awaitable[Any]]], Loop]:
    """Turn a coroutine function into a background `Loop`.

    The interval is the sum of `seconds`, `minutes` and `hours`. With all three at 0
    the next iteration starts as soon as the previous one finishes.

    Args:
        seconds: The seconds part of the interval between iterations.
        minutes: The minutes part of the interval between iterations.
        hours: The hours part of the interval between iterations.
        count: The number of iterations to run, or `None` to run until stopped.
        reconnect: Whether to keep looping after an iteration raises an exception.
        loop: Accepted for compatibility and ignored.

    Returns:
        A decorator that wraps the function in a `Loop`.

    Raises:
        TypeError: The decorated function is not a coroutine function.
        ValueError: `count` is 0 or less, or the interval is negative.

    Example:
        ```python
        from fluxer.ext import tasks

        @tasks.loop(minutes=5)
        async def heartbeat():
            print("still alive")

        heartbeat.start()
        ```
    """

    def decorator(func: Callable[..., Awaitable[Any]]) -> Loop:
        return Loop(func, seconds, hours, minutes, count, reconnect, loop)

    return decorator


__all__ = ("Loop", "loop")
