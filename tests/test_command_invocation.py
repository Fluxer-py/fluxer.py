"""How commands are invoked: context parameter, hooks, ctx.invoke, concurrency, groups."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from fluxer.ext import commands


class Message:
    """Minimal message for invoking commands offline."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.author = SimpleNamespace(id=1, bot=False)
        self.guild = None
        self.guild_id = None
        self.channel = SimpleNamespace(id=5, send=AsyncMock())


async def run(bot: commands.Bot, content: str) -> commands.Context:
    ctx = await bot.get_context(Message(content))  # type: ignore[arg-type]
    await bot.invoke(ctx)
    for _ in range(3):
        await asyncio.sleep(0)
    return ctx


def new_bot() -> commands.Bot:
    return commands.Bot(command_prefix="!", help_command=None)


def errors_of(bot: commands.Bot) -> list[Exception]:
    seen: list[Exception] = []

    @bot.listen("on_command_error")
    async def on_command_error(ctx: commands.Context, error: Exception) -> None:
        seen.append(error)

    return seen


@pytest.mark.asyncio
async def test_context_parameter_can_have_any_name() -> None:
    bot = new_bot()
    seen: list[Any] = []

    @bot.command()
    async def echo(context: commands.Context, word: str) -> None:
        seen.append((context, word))

    ctx = await run(bot, "!echo hello")
    assert seen == [(ctx, "hello")]
    assert list(echo.clean_params) == ["word"]
    await bot.close()


@pytest.mark.asyncio
async def test_cog_command_context_parameter_can_have_any_name() -> None:
    bot = new_bot()
    seen: list[Any] = []

    class Tools(commands.Cog):
        @commands.command()
        async def echo(self, c: commands.Context, word: str) -> None:
            seen.append((self, c, word))

    cog = Tools(bot)
    await bot.add_cog(cog)
    ctx = await run(bot, "!echo hi")
    assert seen == [(cog, ctx, "hi")]
    assert Tools.echo.signature == "<word>"
    await bot.close()


@pytest.mark.asyncio
async def test_ctx_invoke_passes_the_cog_and_keeps_the_context() -> None:
    bot = new_bot()
    seen: list[Any] = []

    class Greeter(commands.Cog):
        @commands.command()
        async def hi(self, ctx: commands.Context, name: str) -> None:
            seen.append((self, name))

        @commands.command()
        async def welcome(self, ctx: commands.Context) -> None:
            hi = bot.get_command("hi")
            assert hi is not None
            await ctx.invoke(hi, "Ada")
            assert ctx.command is not None
            seen.append(ctx.command.name)

    cog = Greeter(bot)
    await bot.add_cog(cog)
    await run(bot, "!welcome")
    assert seen == [(cog, "Ada"), "welcome"]
    await bot.close()


@pytest.mark.asyncio
async def test_hooks_run_in_order_and_after_hooks_run_on_failure() -> None:
    bot = new_bot()
    order: list[str] = []

    @bot.before_invoke
    async def bot_before(ctx: commands.Context) -> None:
        order.append("bot before")

    @bot.after_invoke
    async def bot_after(ctx: commands.Context) -> None:
        order.append(f"bot after failed={ctx.command_failed}")

    class Tools(commands.Cog):
        @commands.command()
        async def boom(self, ctx: commands.Context) -> None:
            order.append("callback")
            raise ValueError("boom")

        @boom.before_invoke
        async def boom_before(self, ctx: commands.Context) -> None:
            order.append(f"command before {type(self).__name__}")

        @boom.after_invoke
        async def boom_after(self, ctx: commands.Context) -> None:
            order.append("command after")

        async def cog_before_invoke(self, ctx: Any) -> None:
            order.append("cog before")

        async def cog_after_invoke(self, ctx: Any) -> None:
            order.append("cog after")

    errors = errors_of(bot)
    await bot.add_cog(Tools(bot))
    await run(bot, "!boom")
    assert order == [
        "command before Tools",
        "cog before",
        "bot before",
        "callback",
        "command after",
        "cog after",
        "bot after failed=True",
    ]
    assert isinstance(errors[0], commands.CommandInvokeError)
    await bot.close()


@pytest.mark.asyncio
async def test_module_level_hook_decorators() -> None:
    bot = new_bot()
    order: list[str] = []

    async def before(ctx: commands.Context) -> None:
        order.append("before")

    async def after(ctx: commands.Context) -> None:
        order.append("after")

    @bot.command()
    @commands.before_invoke(before)
    @commands.after_invoke(after)
    async def ping(ctx: commands.Context) -> None:
        order.append("ping")

    @commands.before_invoke(before)
    @bot.command()
    async def pong(ctx: commands.Context) -> None:
        order.append("pong")

    await run(bot, "!ping")
    await run(bot, "!pong")
    assert order == ["before", "ping", "after", "before", "pong"]
    with pytest.raises(TypeError):
        commands.before_invoke(lambda ctx: None)  # type: ignore[arg-type]
    await bot.close()


@pytest.mark.asyncio
async def test_max_concurrency_never_gains_slots() -> None:
    bot = new_bot()
    errors = errors_of(bot)
    release = asyncio.Event()
    running = 0
    peak = 0
    allowed = False

    def gate(ctx: commands.Context) -> bool:
        return allowed

    @bot.command()
    @commands.max_concurrency(1, commands.BucketType.default, wait=False)
    @commands.check(gate)
    async def slow(ctx: commands.Context) -> None:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await release.wait()
        running -= 1

    # Failed checks must not hand out extra slots.
    for _ in range(3):
        await run(bot, "!slow")
    allowed = True
    first = asyncio.ensure_future(run(bot, "!slow"))
    await asyncio.sleep(0.01)
    # Rejected calls (slot taken) must not hand out extra slots either.
    for _ in range(3):
        await run(bot, "!slow")
    second = asyncio.ensure_future(run(bot, "!slow"))
    await asyncio.sleep(0.01)
    release.set()
    await asyncio.gather(first, second)

    assert peak == 1
    assert sum(isinstance(e, commands.CheckFailure) for e in errors) == 3
    assert sum(isinstance(e, commands.MaxConcurrencyReached) for e in errors) == 4
    await bot.close()


@pytest.mark.asyncio
async def test_group_runs_its_callback_and_checks_before_the_subcommand() -> None:
    bot = new_bot()
    order: list[Any] = []

    @bot.group()
    async def tag(ctx: commands.Context) -> None:
        order.append(("group", ctx.invoked_subcommand, ctx.subcommand_passed))

    @tag.command()
    async def create(ctx: commands.Context, name: str) -> None:
        order.append(("create", name, ctx.invoked_parents, ctx.invoked_with))

    await run(bot, "!tag create news")
    assert order == [
        ("group", create, "create"),
        ("create", "news", ["tag"], "create"),
    ]

    order.clear()
    await run(bot, "!tag")
    await run(bot, "!tag nope")
    assert order == [("group", None, None), ("group", None, "nope")]
    await bot.close()


@pytest.mark.asyncio
async def test_group_check_failure_stops_the_subcommand() -> None:
    bot = new_bot()
    errors = errors_of(bot)
    ran: list[str] = []

    @bot.group()
    @commands.check(lambda ctx: False)
    async def admin(ctx: commands.Context) -> None:
        ran.append("admin")

    @admin.command()
    async def reset(ctx: commands.Context) -> None:
        ran.append("reset")

    await run(bot, "!admin reset")
    assert ran == []
    assert isinstance(errors[0], commands.CheckFailure)
    await bot.close()


@pytest.mark.asyncio
async def test_group_with_invoke_without_command() -> None:
    bot = new_bot()
    ran: list[str] = []

    @bot.group(invoke_without_command=True)
    @commands.check(lambda ctx: False)
    async def math(ctx: commands.Context) -> None:
        ran.append("math")

    @math.command()
    async def add(ctx: commands.Context, a: int, b: int) -> None:
        ran.append(f"add {a + b}")

    await run(bot, "!math add 2 -3")
    assert ran == ["add -1"]
    await bot.close()
