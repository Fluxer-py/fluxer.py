"""Cog class rules, cog_load/cog_unload order, and DisabledCommand from can_run."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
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


def new_bot() -> commands.Bot:
    return commands.Bot(command_prefix="!", help_command=None)


# CogMeta


@pytest.mark.parametrize("attr", ["cog_ping", "bot_ping"])
def test_command_attribute_cannot_use_reserved_prefix(attr: str) -> None:
    async def ping(self: object, ctx: commands.Context) -> None:
        pass

    with pytest.raises(TypeError, match="cog_ or bot_"):
        type("Bad", (commands.Cog,), {attr: commands.command(name="ping")(ping)})


def test_listener_attribute_cannot_use_reserved_prefix() -> None:
    with pytest.raises(TypeError, match=r"Bad\.bot_on_ready"):

        class Bad(commands.Cog):
            @commands.Cog.listener("on_ready")
            async def bot_on_ready(self) -> None:
                pass


def test_special_methods_are_still_allowed() -> None:
    class Fine(commands.Cog):
        async def cog_load(self) -> None:
            pass

        def cog_check(self, ctx: commands.Context) -> bool:
            return True

        def bot_check(self, ctx: commands.Context) -> bool:
            return True

    assert Fine.__cog_commands__ == []


def test_staticmethod_command_is_rejected() -> None:
    async def ping(ctx: commands.Context) -> None:
        pass

    with pytest.raises(TypeError, match="staticmethod"):
        type(
            "Bad",
            (commands.Cog,),
            {"ping": staticmethod(commands.command()(ping))},
        )


def test_listener_must_be_a_coroutine_function() -> None:
    with pytest.raises(TypeError, match="coroutine"):

        class Bad(commands.Cog):
            @commands.Cog.listener()
            def on_ready(self) -> None:
                pass


def test_listener_without_parentheses_is_rejected() -> None:
    async def on_ready(self: object) -> None:
        pass

    with pytest.raises(TypeError, match="parentheses"):
        commands.Cog.listener(on_ready)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_subclass_replaces_base_command_and_listener() -> None:
    seen: list[str] = []

    class Base(commands.Cog):
        @commands.command()
        async def ping(self, ctx: commands.Context) -> None:
            seen.append("base")

        @commands.Cog.listener()
        async def on_ready(self) -> None:
            seen.append("base ready")

    class Child(Base):
        @commands.command()
        async def ping(self, ctx: commands.Context) -> None:
            seen.append("child")

        async def on_ready(self) -> None:
            seen.append("plain method")

    assert len(Child.__cog_commands__) == 1
    assert Child.__cog_listeners__ == []

    bot = new_bot()
    await bot.add_cog(Child(bot))
    ctx = await bot.get_context(Message("!ping"))  # type: ignore[arg-type]
    await bot.invoke(ctx)
    assert seen == ["child"]
    await bot.close()


# cog_load / cog_unload order


@pytest.mark.asyncio
async def test_cog_load_runs_before_anything_is_registered() -> None:
    bot = new_bot()
    observed: list[object] = []

    class Stats(commands.Cog):
        async def cog_load(self) -> None:
            observed.append(bot.get_command("stats"))
            observed.append(bot.get_cog("Stats"))

        @commands.command()
        async def stats(self, ctx: commands.Context) -> None:
            pass

    await bot.add_cog(Stats(bot))
    assert observed == [None, None]
    assert bot.get_command("stats") is not None
    await bot.close()


@pytest.mark.asyncio
async def test_failing_cog_load_adds_nothing() -> None:
    bot = new_bot()

    class Broken(commands.Cog):
        async def cog_load(self) -> None:
            raise RuntimeError("database down")

        def bot_check(self, ctx: commands.Context) -> bool:
            return False

        @commands.command()
        async def broken(self, ctx: commands.Context) -> None:
            pass

        @commands.Cog.listener()
        async def on_ready(self) -> None:
            pass

    checks_before = list(bot._checks)
    listeners_before = len(bot._event_handlers.get("on_ready", []))
    with pytest.raises(RuntimeError, match="database down"):
        await bot.add_cog(Broken(bot))
    assert bot.get_cog("Broken") is None
    assert bot.get_command("broken") is None
    assert len(bot._event_handlers.get("on_ready", [])) == listeners_before
    assert bot._checks == checks_before

    # The same cog can be added once its setup works.
    Broken.cog_load = commands.Cog.cog_load  # type: ignore[method-assign]
    await bot.add_cog(Broken(bot))
    assert bot.get_command("broken") is not None
    await bot.close()


@pytest.mark.asyncio
async def test_name_clash_during_cog_load_unloads_and_raises() -> None:
    bot = new_bot()
    events: list[str] = []

    class Slow(commands.Cog):
        async def cog_load(self) -> None:
            events.append("load")

            @bot.command(name="dup")
            async def other(ctx: commands.Context) -> None:
                pass

            await asyncio.sleep(0)

        async def cog_unload(self) -> None:
            events.append("unload")

        @commands.command()
        async def dup(self, ctx: commands.Context) -> None:
            pass

    with pytest.raises(commands.CommandRegistrationError):
        await bot.add_cog(Slow(bot))
    assert events == ["load", "unload"]
    assert bot.get_cog("Slow") is None
    await bot.close()


@pytest.mark.asyncio
async def test_cog_unload_runs_after_removal_even_when_it_fails() -> None:
    bot = new_bot()
    observed: list[object] = []

    class Temp(commands.Cog):
        async def cog_unload(self) -> None:
            observed.append(bot.get_command("temp"))
            observed.append(bot.get_cog("Temp"))
            raise RuntimeError("cleanup failed")

        @commands.command()
        async def temp(self, ctx: commands.Context) -> None:
            pass

    await bot.add_cog(Temp(bot))
    with pytest.raises(RuntimeError, match="cleanup failed"):
        await bot.remove_cog("Temp")
    assert observed == [None, None]
    assert bot.get_command("temp") is None
    assert bot.get_cog("Temp") is None
    await bot.close()


# DisabledCommand from can_run


@pytest.mark.asyncio
async def test_can_run_raises_disabled_command_before_checks() -> None:
    bot = new_bot()
    ran: list[str] = []

    def check(ctx: commands.Context) -> bool:
        ran.append("check")
        return True

    @bot.command(enabled=False)
    @commands.check(check)
    async def off(ctx: commands.Context) -> None:
        pass

    ctx = await bot.get_context(Message("!off"))  # type: ignore[arg-type]
    with pytest.raises(commands.DisabledCommand):
        await off.can_run(ctx)
    assert ran == []

    off.enabled = True
    assert await off.can_run(ctx) is True
    assert ran == ["check"]
    await bot.close()


@pytest.mark.asyncio
async def test_invoking_disabled_command_reports_disabled_command() -> None:
    bot = new_bot()
    errors: list[Exception] = []

    @bot.listen("on_command_error")
    async def on_command_error(ctx: commands.Context, error: Exception) -> None:
        errors.append(error)

    @bot.command(enabled=False)
    async def off(ctx: commands.Context) -> None:
        pass

    ctx = await bot.get_context(Message("!off"))  # type: ignore[arg-type]
    await bot.invoke(ctx)
    for _ in range(3):
        await asyncio.sleep(0)
    assert len(errors) == 1
    assert isinstance(errors[0], commands.DisabledCommand)
    await bot.close()
