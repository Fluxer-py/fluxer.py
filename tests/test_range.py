"""commands.Range and RangeError: limits on numbers and text length."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import AsyncMock

import pytest

from fluxer.ext import commands
from fluxer.ext.commands.converter import Range as RangeConverter


class Message:
    """Minimal message for invoking commands offline."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.author = SimpleNamespace(id=1, bot=False)
        self.guild = None
        self.guild_id = None
        self.channel = SimpleNamespace(id=5, send=AsyncMock())


def new_bot() -> tuple[commands.Bot, list[Exception]]:
    bot = commands.Bot(command_prefix="!", help_command=None)
    errors: list[Exception] = []

    @bot.listen("on_command_error")
    async def on_command_error(ctx: commands.Context, error: Exception) -> None:
        errors.append(error)

    return bot, errors


async def run(bot: commands.Bot, content: str) -> None:
    ctx = await bot.get_context(Message(content))  # type: ignore[arg-type]
    await bot.invoke(ctx)
    for _ in range(3):
        await asyncio.sleep(0)


# Building ranges


def test_class_getitem_forms() -> None:
    both: Any = commands.Range[int, 1, 10]
    assert isinstance(both, RangeConverter)
    assert (both.annotation, both.min, both.max) == (int, 1, 10)

    minimum: Any = commands.Range[int, 10]
    assert (minimum.min, minimum.max) == (10, None)

    maximum: Any = commands.Range[float, None, 2]
    assert (maximum.annotation, maximum.min, maximum.max) == (float, None, 2.0)
    assert isinstance(maximum.max, float)

    text: Any = commands.Range[str, 3, 20]
    assert (text.annotation, text.min, text.max) == (str, 3, 20)
    assert repr(text) == "Range[str, 3, 20]"


@pytest.mark.parametrize(
    "params",
    [
        (int,),
        (int, 1, 2, 3),
        (int, None, None),
        (int, None),
        (int, 1, 2.0),
        (bool, 1, 2),
        (list, 1, 2),
    ],
)
def test_invalid_ranges_raise_type_error(params: tuple[Any, ...]) -> None:
    with pytest.raises(TypeError):
        RangeConverter[params]  # type: ignore[misc]


def test_non_tuple_and_inverted_limits_raise_type_error() -> None:
    with pytest.raises(TypeError):
        RangeConverter[int]  # type: ignore[misc]
    with pytest.raises(TypeError, match="larger"):
        RangeConverter[int, 10, 1]  # type: ignore[misc]


def test_range_works_in_unions() -> None:
    optional: Any = commands.Range[int, 1, 5] | None  # type: ignore[operator]
    reversed_optional: Any = None | commands.Range[int, 1, 5]  # type: ignore[operator]
    assert type(None) in optional.__args__
    assert type(None) in reversed_optional.__args__
    assert Optional[commands.Range[int, 1, 5]] is not None  # noqa: UP045


# Converting


@pytest.mark.asyncio
async def test_int_range_accepts_values_inside_inclusive_limits() -> None:
    bot, errors = new_bot()
    seen: list[int] = []

    @bot.command()
    async def roll(ctx: commands.Context, sides: commands.Range[int, 2, 100]) -> None:
        seen.append(sides)

    for text in ("2", "50", "100"):
        await run(bot, f"!roll {text}")
    assert seen == [2, 50, 100]
    assert errors == []
    await bot.close()


@pytest.mark.asyncio
async def test_int_range_rejects_values_outside_limits() -> None:
    bot, errors = new_bot()

    @bot.command()
    async def roll(ctx: commands.Context, sides: commands.Range[int, 2, 100]) -> None:
        pass

    await run(bot, "!roll 1")
    await run(bot, "!roll 101")
    await run(bot, "!roll many")
    first, second, third = errors
    assert isinstance(first, commands.RangeError)
    assert (first.value, first.minimum, first.maximum) == (1, 2, 100)
    assert str(first) == "Value must be between 2 and 100, got 1"
    assert isinstance(second, commands.RangeError) and second.value == 101
    assert isinstance(third, commands.BadArgument)
    assert not isinstance(third, commands.RangeError)
    await bot.close()


@pytest.mark.asyncio
async def test_float_range_with_only_a_maximum() -> None:
    bot, errors = new_bot()
    seen: list[float] = []

    @bot.command()
    async def volume(
        ctx: commands.Context, level: commands.Range[float, None, 1.0]
    ) -> None:
        seen.append(level)

    await run(bot, "!volume 0.5")
    await run(bot, "!volume -3")
    await run(bot, "!volume 1.5")
    assert seen == [0.5, -3.0]
    (error,) = errors
    assert isinstance(error, commands.RangeError)
    assert str(error) == "Value must be at most 1.0, got 1.5"
    await bot.close()


@pytest.mark.asyncio
async def test_str_range_checks_the_length() -> None:
    bot, errors = new_bot()
    seen: list[str] = []

    @bot.command()
    async def nick(ctx: commands.Context, *, name: commands.Range[str, 3]) -> None:
        seen.append(name)

    await run(bot, "!nick hello world")
    await run(bot, "!nick ab")
    await run(bot, "!nick a")
    assert seen == ["hello world"]
    short, single = errors
    assert isinstance(short, commands.RangeError)
    assert short.value == "ab"
    assert str(short) == "Text must be at least 3 characters long, got 2 characters"
    assert str(single).endswith("got 1 character")
    await bot.close()


@pytest.mark.asyncio
async def test_optional_range_falls_back_to_none() -> None:
    bot, errors = new_bot()
    seen: list[Any] = []

    @bot.command()
    async def page(
        ctx: commands.Context, number: commands.Range[int, 1, 5] | None = None
    ) -> None:
        seen.append(number)

    await run(bot, "!page 3")
    await run(bot, "!page 9")
    await run(bot, "!page")
    assert seen == [3, None, None]
    assert errors == []
    await bot.close()


@pytest.mark.asyncio
async def test_range_in_greedy_and_varargs() -> None:
    bot, errors = new_bot()
    seen: list[Any] = []

    @bot.command()
    async def pick(
        ctx: commands.Context,
        numbers: commands.Greedy[commands.Range[int, 1, 9]],
        *rest: str,
    ) -> None:
        seen.append((numbers, rest))

    await run(bot, "!pick 1 2 30 x")
    assert seen == [([1, 2], ("30", "x"))]
    assert errors == []
    await bot.close()


@pytest.mark.asyncio
async def test_range_error_reaches_command_error_handler() -> None:
    bot, errors = new_bot()
    handled: list[str] = []

    @bot.command()
    async def roll(ctx: commands.Context, sides: commands.Range[int, 2, 6]) -> None:
        pass

    @roll.error
    async def roll_error(ctx: commands.Context, error: Exception) -> None:
        if isinstance(error, commands.RangeError):
            handled.append(f"{error.minimum}-{error.maximum}")

    await run(bot, "!roll 9")
    assert handled == ["2-6"]
    await bot.close()


def test_range_error_messages() -> None:
    assert str(commands.RangeError(0, 1, None)) == "Value must be at least 1, got 0"
    assert (
        str(commands.RangeError("abcdef", None, 5))
        == "Text must be at most 5 characters long, got 6 characters"
    )
    error = commands.RangeError(7, 1, 5)
    assert isinstance(error, commands.BadArgument)
    assert (error.value, error.minimum, error.maximum) == (7, 1, 5)
