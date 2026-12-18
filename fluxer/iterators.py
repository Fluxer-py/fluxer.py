"""`ListAsyncIterator`, an async iterator over an in-memory list.

It supports `async for` plus the chainable helpers `next()`, `flatten()`, `map()`
and `filter()`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Generic, TypeVar

T = TypeVar("T")
U = TypeVar("U")


class _AsyncIterator(AsyncIterator[T]):
    async def next(self) -> T:
        """Return the next item.

        Returns:
            The next item.

        Raises:
            StopAsyncIteration: There are no items left.
        """
        return await self.__anext__()

    async def flatten(self) -> list[T]:
        """Collect the remaining items into a list.

        Returns:
            Every item not consumed yet, in order.
        """
        return [item async for item in self]

    def map(self, func: Callable[[T], U]) -> "_MappedAsyncIterator[T, U]":
        """Return an iterator that applies `func` to each item.

        Args:
            func: A regular (non-async) function called with each item; its
                return value is yielded instead of the item.

        Returns:
            A new async iterator over the transformed items.
        """
        return _MappedAsyncIterator(self, func)

    def filter(self, predicate: Callable[[T], bool]) -> "_FilteredAsyncIterator[T]":
        """Return an iterator that skips items failing `predicate`.

        Args:
            predicate: A regular (non-async) function called with each item;
                items for which it returns a falsy value are skipped.

        Returns:
            A new async iterator over the matching items.
        """
        return _FilteredAsyncIterator(self, predicate)


class ListAsyncIterator(_AsyncIterator[T], Generic[T]):
    """An async iterator over a list that is already in memory.

    Wrap a list in it to use it with `async for` and the chainable helpers
    `map()` and `filter()`; `flatten()` turns it back into a list.

    Attributes:
        values: The list being iterated over.
        index: The zero-based position of the next item to yield.
    """

    def __init__(self, values: list[T]) -> None:
        """Create an iterator over `values`.

        Args:
            values: The items to yield, in order. The list is not copied.
        """
        self.values: list[T] = values
        self.index: int = 0

    def __aiter__(self) -> "ListAsyncIterator[T]":
        """Return this iterator."""
        return self

    async def __anext__(self) -> T:
        """Return the next item, or raise `StopAsyncIteration` at the end."""
        if self.index >= len(self.values):
            raise StopAsyncIteration
        value = self.values[self.index]
        self.index += 1
        return value


class _MappedAsyncIterator(_AsyncIterator[U], Generic[T, U]):
    def __init__(self, iterator: AsyncIterator[T], func: Callable[[T], U]) -> None:
        self.iterator: AsyncIterator[T] = iterator
        self.func: Callable[[T], U] = func

    def __aiter__(self) -> "_MappedAsyncIterator[T, U]":
        return self

    async def __anext__(self) -> U:
        return self.func(await self.iterator.__anext__())


class _FilteredAsyncIterator(_AsyncIterator[T], Generic[T]):
    def __init__(
        self, iterator: AsyncIterator[T], predicate: Callable[[T], bool]
    ) -> None:
        self.iterator: AsyncIterator[T] = iterator
        self.predicate: Callable[[T], bool] = predicate

    def __aiter__(self) -> "_FilteredAsyncIterator[T]":
        return self

    async def __anext__(self) -> T:
        while True:
            value = await self.iterator.__anext__()
            if self.predicate(value):
                return value


__all__ = ("ListAsyncIterator",)
