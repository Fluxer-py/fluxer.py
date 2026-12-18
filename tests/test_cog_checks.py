"""Cog-level checks: cog_check, bot_check and bot_check_once."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from fluxer.ext import commands


class Message:
    """Minimal message for invoking commands offline."""

    def __init__(self, content: str, author_id: int = 1) -> None:
        self.content = content
        self.author = SimpleNamespace(id=author_id, bot=False)
        self.guild = None
        self.guild_id = None
        self.channel = SimpleNamespace(id=5, send=AsyncMock())


async def run(bot: commands.Bot, content: str, author_id: int = 1) -> commands.Context:
    ctx = await bot.get_context(Message(content, author_id))  # type: ignore[arg-type]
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
async def test_cog_check_guards_only_the_cogs_commands() -> None:
    bot = new_bot()
    errors = errors_of(bot)
    ran: list[str] = []

    class Admin(commands.Cog):
        def cog_check(self, ctx: commands.Context) -> bool:
            return ctx.author.id == 42

        @commands.command()
        async def secret(self, ctx: commands.Context) -> None:
            ran.append("secret")

    @bot.command()
    async def public(ctx: commands.Context) -> None:
        ran.append("public")

    await bot.add_cog(Admin(bot))
    await run(bot, "!secret", author_id=1)
    await run(bot, "!public", author_id=1)
    await run(bot, "!secret", author_id=42)

    assert ran == ["public", "secret"]
    assert len(errors) == 1
    assert isinstance(errors[0], commands.CheckFailure)
    assert "secret" in str(errors[0])
    await bot.close()


@pytest.mark.asyncio
async def test_cog_check_can_be_a_coroutine_and_covers_subcommands() -> None:
    bot = new_bot()
    errors = errors_of(bot)
    seen: list[str] = []

    class Settings(commands.Cog):
        async def cog_check(self, ctx: commands.Context) -> bool:
            assert ctx.command is not None
            seen.append(ctx.command.qualified_name)
            return ctx.command.name != "reset"

        @commands.group(invoke_without_command=True)
        async def config(self, ctx: commands.Context) -> None:
            pass

        @config.command()
        async def reset(self, ctx: commands.Context) -> None:
            seen.append("reset ran")

    await bot.add_cog(Settings(bot))
    await run(bot, "!config reset")

    assert seen == ["config reset"]
    assert len(errors) == 1
    assert isinstance(errors[0], commands.CheckFailure)
    await bot.close()


@pytest.mark.asyncio
async def test_checks_run_global_then_cog_then_command_and_stop_early() -> None:
    bot = new_bot()
    order: list[str] = []
    cog_result = True

    @bot.check
    def global_check(ctx: commands.Context) -> bool:
        order.append("global")
        return True

    def command_check(ctx: commands.Context) -> bool:
        order.append("command")
        return True

    class Tools(commands.Cog):
        def cog_check(self, ctx: commands.Context) -> bool:
            order.append("cog")
            return cog_result

        @commands.command()
        @commands.check(command_check)
        async def tool(self, ctx: commands.Context) -> None:
            order.append("callback")

    await bot.add_cog(Tools(bot))
    await run(bot, "!tool")
    assert order == ["global", "cog", "command", "callback"]

    order.clear()
    cog_result = False
    await run(bot, "!tool")
    assert order == ["global", "cog"]
    await bot.close()


@pytest.mark.asyncio
async def test_cog_check_errors_propagate_unchanged() -> None:
    bot = new_bot()
    errors = errors_of(bot)

    class Owner(commands.Cog):
        async def cog_check(self, ctx: commands.Context) -> bool:
            raise commands.NotOwner("owners only")

        @commands.command()
        async def shutdown(self, ctx: commands.Context) -> None:
            pass

    await bot.add_cog(Owner(bot))
    await run(bot, "!shutdown")
    assert len(errors) == 1
    assert isinstance(errors[0], commands.NotOwner)
    await bot.close()


@pytest.mark.asyncio
async def test_can_run_sets_and_restores_ctx_command() -> None:
    bot = new_bot()
    seen: list[Any] = []

    class Tools(commands.Cog):
        def cog_check(self, ctx: commands.Context) -> bool:
            seen.append(ctx.command)
            return False

        @commands.command()
        async def hidden_tool(self, ctx: commands.Context) -> None:
            pass

    @bot.command()
    async def other(ctx: commands.Context) -> None:
        pass

    await bot.add_cog(Tools(bot))
    ctx = await bot.get_context(Message("!other"))  # type: ignore[arg-type]
    tool = bot.get_command("hidden_tool")
    assert tool is not None and ctx.command is other

    with pytest.raises(commands.CheckFailure):
        await tool.can_run(ctx)
    assert seen == [tool]
    assert ctx.command is other
    await bot.close()


@pytest.mark.asyncio
async def test_help_hides_commands_whose_cog_check_fails() -> None:
    bot = commands.Bot(command_prefix="!")

    class Staff(commands.Cog):
        def cog_check(self, ctx: commands.Context) -> bool:
            return False

        @commands.command()
        async def ban(self, ctx: commands.Context) -> None:
            pass

    @bot.command()
    async def ping(ctx: commands.Context) -> None:
        pass

    await bot.add_cog(Staff(bot))
    help_command = bot.help_command
    assert help_command is not None
    ctx = await bot.get_context(Message("!help"))  # type: ignore[arg-type]
    help_command.context = ctx
    shown = await help_command.filter_commands(bot.commands)
    assert [command.name for command in shown] == ["help", "ping"]
    assert ctx.command is bot.get_command("help")
    await bot.close()


@pytest.mark.asyncio
async def test_bot_check_is_added_and_removed_with_the_cog() -> None:
    bot = new_bot()
    errors = errors_of(bot)
    ran: list[str] = []

    class Lockdown(commands.Cog):
        async def bot_check(self, ctx: commands.Context) -> bool:
            return ctx.author.id == 42

    @bot.command()
    async def ping(ctx: commands.Context) -> None:
        ran.append("ping")

    cog = Lockdown(bot)
    await bot.add_cog(cog)
    assert bot._checks == [cog.bot_check]
    assert bot._check_once == []
    await run(bot, "!ping", author_id=1)
    await run(bot, "!ping", author_id=42)
    assert ran == ["ping"]
    assert len(errors) == 1
    assert isinstance(errors[0], commands.CheckFailure)

    await bot.remove_cog("Lockdown")
    assert bot._checks == []
    await run(bot, "!ping", author_id=1)
    assert ran == ["ping", "ping"]
    await bot.close()


@pytest.mark.asyncio
async def test_bot_check_once_runs_once_per_message() -> None:
    bot = new_bot()
    errors = errors_of(bot)
    calls: list[str] = []
    allow = True

    class Gate(commands.Cog):
        def bot_check_once(self, ctx: commands.Context) -> bool:
            assert ctx.command is not None
            calls.append(ctx.command.qualified_name)
            return allow

    @bot.group()
    async def outer(ctx: commands.Context) -> None:
        pass

    @outer.command()
    async def inner(ctx: commands.Context) -> None:
        pass

    cog = Gate(bot)
    await bot.add_cog(cog)
    assert bot._check_once == [cog.bot_check_once]
    assert bot._checks == []
    await run(bot, "!outer inner")
    assert calls == ["outer"]

    allow = False
    await run(bot, "!outer inner")
    assert len(errors) == 1
    assert isinstance(errors[0], commands.CheckFailure)

    await bot.remove_cog("Gate")
    assert bot._check_once == []
    await bot.close()


@pytest.mark.asyncio
async def test_cog_without_overrides_adds_no_checks() -> None:
    bot = new_bot()

    class Plain(commands.Cog):
        @commands.command()
        async def hello(self, ctx: commands.Context) -> None:
            pass

    cog = Plain(bot)
    await bot.add_cog(cog)
    assert bot._checks == []
    assert bot._check_once == []
    assert cog.cog_check(None) is True
    assert cog.bot_check(None) is True
    assert cog.bot_check_once(None) is True
    await bot.close()


@pytest.mark.asyncio
async def test_global_checks_stop_at_the_first_failure() -> None:
    bot = new_bot()
    order: list[str] = []

    @bot.check
    def first(ctx: commands.Context) -> bool:
        order.append("first")
        return False

    @bot.check
    def second(ctx: commands.Context) -> bool:
        order.append("second")
        return True

    ctx = await bot.get_context(Message("!nothing"))  # type: ignore[arg-type]
    assert await bot.can_run(ctx) is False
    assert order == ["first"]
    await bot.close()
