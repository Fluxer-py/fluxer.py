"""Context.reinvoke and Command.reinvoke: re-parsing, restart, hooks and state."""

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


async def context_for(bot: commands.Bot, content: str) -> commands.Context:
    return await bot.get_context(Message(content))  # type: ignore[arg-type]


async def run(bot: commands.Bot, content: str) -> commands.Context:
    ctx = await context_for(bot, content)
    await bot.invoke(ctx)
    for _ in range(3):
        await asyncio.sleep(0)
    return ctx


def new_bot() -> commands.Bot:
    return commands.Bot(command_prefix="!", help_command=None)


@pytest.mark.asyncio
async def test_reinvoke_parses_the_arguments_again_and_skips_checks() -> None:
    bot = new_bot()
    calls: list[tuple[str, int]] = []
    allowed = True

    @bot.command()
    @commands.check(lambda ctx: allowed)
    @commands.cooldown(1, 60)
    async def echo(ctx: commands.Context, word: str, times: int) -> str:
        calls.append((word, times))
        return word * times

    ctx = await run(bot, "!echo hi 2")
    assert calls == [("hi", 2)]

    allowed = False
    assert await ctx.reinvoke() == "hihi"
    assert await ctx.reinvoke(restart=False) == "hihi"
    assert calls == [("hi", 2)] * 3
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_skips_the_enabled_flag_and_concurrency_limit() -> None:
    bot = new_bot()
    calls: list[str] = []

    @bot.command(enabled=False)
    @commands.max_concurrency(1)
    async def off(ctx: commands.Context) -> None:
        calls.append("off")

    ctx = await context_for(bot, "!off")
    await off._max_concurrency.acquire(ctx.message)  # type: ignore[union-attr]
    await ctx.reinvoke()
    assert calls == ["off"]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_after_cooldown_error_from_handler() -> None:
    bot = new_bot()
    calls: list[str] = []
    retried: list[Any] = []

    @bot.command()
    @commands.cooldown(1, 60)
    async def daily(ctx: commands.Context) -> None:
        calls.append("daily")

    @bot.listen("on_command_error")
    async def on_command_error(ctx: commands.Context, error: Exception) -> None:
        if isinstance(error, commands.CommandOnCooldown):
            retried.append(await ctx.reinvoke())

    await run(bot, "!daily")
    await run(bot, "!daily")
    assert calls == ["daily", "daily"]
    assert retried == [None]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_restart_runs_the_parent_group_again() -> None:
    bot = new_bot()
    order: list[Any] = []

    @bot.group()
    async def tag(ctx: commands.Context) -> None:
        order.append(("tag", ctx.invoked_subcommand, ctx.subcommand_passed))

    @tag.command()
    async def create(ctx: commands.Context, name: str) -> None:
        order.append(("create", name, list(ctx.invoked_parents), ctx.invoked_with))

    ctx = await run(bot, "!  tag create news")
    order.clear()

    await ctx.reinvoke()
    assert order == [
        ("tag", create, "create"),
        ("create", "news", ["tag"], "create"),
    ]

    order.clear()
    await ctx.reinvoke(restart=False)
    assert order == [("create", "news", ["tag"], "create")]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_restart_false_rereads_only_the_failed_command() -> None:
    bot = new_bot()
    order: list[Any] = []
    attempts: list[int] = []

    @bot.group()
    async def math(ctx: commands.Context, scale: int) -> None:
        order.append(("math", scale))

    @math.command()
    async def add(ctx: commands.Context, a: int, b: int) -> int:
        attempts.append(a + b)
        if len(attempts) == 1:
            raise RuntimeError("first try fails")
        order.append(("add", a, b))
        return a + b

    errors: list[Exception] = []

    @bot.listen("on_command_error")
    async def on_command_error(ctx: commands.Context, error: Exception) -> None:
        errors.append(error)

    ctx = await run(bot, "!math 10 add 1 2")
    assert isinstance(errors[0], commands.CommandInvokeError)
    assert ctx.command is add
    order.clear()

    assert await ctx.reinvoke(restart=False) == 3
    assert order == [("add", 1, 2)]
    assert ctx.args[-2:] == [1, 2]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_invoke_without_command_group() -> None:
    bot = new_bot()
    order: list[Any] = []

    @bot.group(invoke_without_command=True)
    async def settings(ctx: commands.Context, value: str = "none") -> None:
        order.append(("settings", value))

    @settings.command()
    async def show(ctx: commands.Context) -> None:
        order.append(("show",))

    ctx = await run(bot, "!settings loud")
    order.clear()
    await ctx.reinvoke()
    assert order == [("settings", "loud")]

    ctx = await run(bot, "!settings show")
    order.clear()
    await ctx.reinvoke()
    assert order == [("show",)]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_calls_hooks_only_when_asked() -> None:
    bot = new_bot()
    order: list[str] = []

    @bot.before_invoke
    async def before(ctx: commands.Context) -> None:
        order.append("bot before")

    @bot.after_invoke
    async def after(ctx: commands.Context) -> None:
        order.append("bot after")

    class Tools(commands.Cog):
        async def cog_before_invoke(self, ctx: commands.Context) -> None:
            order.append("cog before")

        async def cog_after_invoke(self, ctx: commands.Context) -> None:
            order.append("cog after")

        @commands.command()
        async def ping(self, ctx: commands.Context) -> None:
            order.append("ping")

        @ping.before_invoke
        async def ping_before(self, ctx: commands.Context) -> None:
            order.append("command before")

        @ping.after_invoke
        async def ping_after(self, ctx: commands.Context) -> None:
            order.append("command after")

    await bot.add_cog(Tools(bot))
    ctx = await context_for(bot, "!ping")

    await ctx.reinvoke()
    assert order == ["ping"]

    order.clear()
    await ctx.reinvoke(call_hooks=True)
    assert order == [
        "command before",
        "cog before",
        "bot before",
        "ping",
        "command after",
        "cog after",
        "bot after",
    ]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_after_hooks_run_when_callback_fails() -> None:
    bot = new_bot()
    order: list[str] = []

    @bot.after_invoke
    async def after(ctx: commands.Context) -> None:
        order.append("after")

    @bot.command()
    async def boom(ctx: commands.Context) -> None:
        raise LookupError("boom")

    ctx = await context_for(bot, "!boom")
    with pytest.raises(LookupError):
        await ctx.reinvoke(call_hooks=True)
    assert order == ["after"]
    assert ctx.command_failed is True
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_raises_errors_without_dispatching_them() -> None:
    bot = new_bot()
    errors: list[Exception] = []

    @bot.listen("on_command_error")
    async def on_command_error(ctx: commands.Context, error: Exception) -> None:
        errors.append(error)

    @bot.command()
    async def need(ctx: commands.Context, value: int) -> None:
        pass

    ctx = await context_for(bot, "!need")
    with pytest.raises(commands.MissingRequiredArgument):
        await ctx.reinvoke()
    ctx = await context_for(bot, "!need abc")
    with pytest.raises(commands.BadArgument):
        await ctx.reinvoke()
    for _ in range(3):
        await asyncio.sleep(0)
    assert errors == []
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_restores_context_state() -> None:
    bot = new_bot()

    @bot.group()
    async def tag(ctx: commands.Context) -> None:
        pass

    @tag.command()
    async def create(ctx: commands.Context, name: str) -> None:
        pass

    ctx = await run(bot, "!tag create news")
    view = ctx.view
    assert view is not None
    before = (
        view.index,
        view.previous,
        ctx.command,
        ctx.invoked_with,
        ctx.invoked_subcommand,
        ctx.subcommand_passed,
        ctx.invoked_parents,
    )
    parents = ctx.invoked_parents

    for restart in (True, False):
        await ctx.reinvoke(restart=restart)
        after = (
            view.index,
            view.previous,
            ctx.command,
            ctx.invoked_with,
            ctx.invoked_subcommand,
            ctx.subcommand_passed,
            ctx.invoked_parents,
        )
        assert after == before
        assert ctx.invoked_parents is parents
        assert parents == ["tag"]
    await bot.close()


@pytest.mark.asyncio
async def test_reinvoke_without_a_command_raises_value_error() -> None:
    bot = new_bot()
    ctx = await context_for(bot, "!missing")
    with pytest.raises(ValueError):
        await ctx.reinvoke()
    ctx = await context_for(bot, "no prefix")
    with pytest.raises(ValueError):
        await ctx.reinvoke()
    await bot.close()


@pytest.mark.asyncio
async def test_command_parent_helpers() -> None:
    bot = new_bot()

    @bot.group()
    async def tag(ctx: commands.Context) -> None:
        pass

    @tag.group()
    async def edit(ctx: commands.Context) -> None:
        pass

    @edit.command()
    async def name(ctx: commands.Context) -> None:
        pass

    assert name.parents == [edit, tag]
    assert name.root_parent is tag
    assert name.full_parent_name == "tag edit"
    assert tag.parents == []
    assert tag.root_parent is None
    assert tag.full_parent_name == ""
    await bot.close()
