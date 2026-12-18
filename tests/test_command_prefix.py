"""Command prefixes: strings, lists, mentions, sync and async prefix functions."""

from types import SimpleNamespace

import pytest

from fluxer.ext import commands

BOT_ID = 999


class Message:
    """Minimal message for resolving a command context offline."""

    def __init__(self, content: str, guild_id: int | None = None) -> None:
        self.content = content
        self.author = SimpleNamespace(id=1, bot=False)
        self.guild = None if guild_id is None else SimpleNamespace(id=guild_id)
        self.guild_id = guild_id


def make_bot(prefix: commands.bot.Prefix) -> commands.Bot:
    bot = commands.Bot(command_prefix=prefix, help_command=None)
    bot._user = SimpleNamespace(id=BOT_ID)  # type: ignore[assignment]

    @bot.command()
    async def ping(ctx: commands.Context) -> None:
        """Reply with pong."""

    return bot


async def resolve(bot: commands.Bot, content: str, guild_id: int | None = None):
    return await bot.get_context(Message(content, guild_id))  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_string_prefix() -> None:
    bot = make_bot("!")
    ctx = await resolve(bot, "!ping")
    assert ctx.prefix == "!"
    assert ctx.command is bot.get_command("ping")
    assert (await resolve(bot, "?ping")).prefix is None


@pytest.mark.asyncio
async def test_prefix_list_prefers_longest_match() -> None:
    bot = make_bot(["!", "!!", "?"])
    assert (await resolve(bot, "!!ping")).prefix == "!!"
    assert (await resolve(bot, "?ping")).prefix == "?"
    assert (await resolve(bot, "!ping")).command is bot.get_command("ping")


@pytest.mark.asyncio
async def test_when_mentioned_or() -> None:
    bot = make_bot(commands.when_mentioned_or("!"))
    for content in (f"<@{BOT_ID}> ping", f"<@!{BOT_ID}> ping", "!ping"):
        ctx = await resolve(bot, content)
        assert ctx.command is bot.get_command("ping"), content


def test_when_mentioned_before_login() -> None:
    bot = commands.Bot(command_prefix=commands.when_mentioned, help_command=None)
    assert commands.when_mentioned(bot, Message("")) == []  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_sync_prefix_function_per_guild() -> None:
    prefixes = {1: "$"}

    def get_prefix(bot: commands.Bot, message: Message) -> str:
        if message.guild is None:
            return "!"
        return prefixes.get(message.guild.id, "!")

    bot = make_bot(get_prefix)  # type: ignore[arg-type]
    assert (await resolve(bot, "$ping", guild_id=1)).prefix == "$"
    assert (await resolve(bot, "!ping", guild_id=1)).prefix is None
    assert (await resolve(bot, "!ping", guild_id=2)).prefix == "!"
    assert (await resolve(bot, "!ping")).prefix == "!"


@pytest.mark.asyncio
async def test_async_prefix_function_returning_list() -> None:
    async def get_prefix(bot: commands.Bot, message: Message) -> list[str]:
        return commands.when_mentioned_or("%")(bot, message)  # type: ignore[arg-type]

    bot = make_bot(get_prefix)  # type: ignore[arg-type]
    assert (await resolve(bot, "%ping")).prefix == "%"
    assert (await resolve(bot, f"<@{BOT_ID}> ping")).command is bot.get_command("ping")


@pytest.mark.asyncio
async def test_get_prefix_override() -> None:
    class MyBot(commands.Bot):
        async def get_prefix(self, message):  # type: ignore[override]
            return ">" if message.guild is not None else "!"

    bot = MyBot(command_prefix="!", help_command=None)
    assert (await bot.get_context(Message(">x", guild_id=5))).prefix == ">"  # type: ignore[arg-type]
    assert (await bot.get_context(Message("!x"))).prefix == "!"  # type: ignore[arg-type]
