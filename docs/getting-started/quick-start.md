---
icon: lucide/bot
---

# Quick Start

!!! danger
    This documentation is a _Work in Progress_ and only meant to be used with the current [rework version](https://github.com/Fluxer-py/fluxer.py/tree/rework) of Fluxer.py, if you are not sure you're using it, you're probably using the stable 0.4.2 version and this docs might not work for  you.

Install fluxer.py and get a bot token first, as shown on the
[Installation](installation.md) page.

A simple bot with a ping command:

```py
import os

import fluxer
from fluxer.ext import commands

bot = fluxer.Bot(command_prefix="!")

@bot.event
async def on_ready():
    print(f"Bot is ready! Logged in as {bot.user}")

@bot.command()
async def ping(ctx: commands.Context):
    await ctx.reply("Pong!")

if __name__ == "__main__":
    bot.run(os.environ["FLUXER_TOKEN"])
```

`bot.run()` blocks until the bot stops. To start it from your own async code,
see [Running your bot](../guide/running.md).

`fluxer.Bot` is the command bot exported from `fluxer.ext.commands`. Its help
command is available as soon as you create the bot with a prefix. Users can run
`!help` to list commands and `!help ping` for details about `ping`.

Commands with aliases and groups are included too:

```py
@bot.command(aliases=["hi"])
async def greet(ctx: commands.Context):
    """Greet the caller."""
    await ctx.reply("Hello!")

@bot.group()
async def tools(ctx: commands.Context):
    """Utility commands."""

@tools.command(aliases=["ls"])
async def list_items(ctx: commands.Context):
    """List available items."""
```

Use `!help greet` or `!help hi` for the aliased command, `!help tools` for the
group, and `!help tools list_items` or `!help tools ls` for its subcommand.
Pass `help_command=None` when constructing the bot to disable built-in help,
or provide a `commands.HelpCommand` instance to replace it. A command prefix
is required when constructing `fluxer.Bot`.

### Command prefixes

`command_prefix` accepts a single string or a list of strings. With a list, the
bot answers to any of them, and the longest matching prefix wins, so `"!!"` and
`"!"` can be used together:

```py
bot = fluxer.Bot(command_prefix=["!", "?"])
```

To answer to a mention of the bot, use `commands.when_mentioned`, or
`commands.when_mentioned_or(...)` to combine mentions with other prefixes:

```py
bot = fluxer.Bot(command_prefix=commands.when_mentioned_or("!"))
```

`command_prefix` can also be a function that receives the bot and the message
and returns a string or a list of strings. It runs for every message, which
makes per-community prefixes possible. It can be a normal function or an
`async` one, so it can read from a database:

```py
DEFAULT_PREFIX = "!"
prefixes: dict[int, str] = {}  # community ID -> prefix, loaded however you like

async def get_prefix(bot: fluxer.Bot, message: fluxer.Message) -> list[str]:
    if message.guild is None:  # DMs have no community settings
        return commands.when_mentioned_or(DEFAULT_PREFIX)(bot, message)
    prefix = prefixes.get(message.guild.id, DEFAULT_PREFIX)
    return commands.when_mentioned_or(prefix)(bot, message)

bot = fluxer.Bot(command_prefix=get_prefix)

@bot.command()
@commands.guild_only()
async def setprefix(ctx: commands.Context, prefix: str):
    """Change the prefix for this community."""
    prefixes[ctx.guild.id] = prefix
    await ctx.reply(f"Prefix set to `{prefix}`")
```

Keep the mention in the list when prefixes are configurable: if someone forgets
the prefix they set, `@bot help` still works.

In a `fluxer.Bot` subclass you can override `get_prefix` instead of passing a
function. Whatever it returns is used for that message, and `ctx.prefix` holds
the prefix that was matched:

```py
class MyBot(fluxer.Bot):
    def __init__(self):
        super().__init__(command_prefix=DEFAULT_PREFIX)

    async def get_prefix(self, message: fluxer.Message) -> str | list[str]:
        if message.guild is None:
            return DEFAULT_PREFIX
        return prefixes.get(message.guild.id, DEFAULT_PREFIX)
```

### Hidden commands

Pass `hidden=True` to keep a command or group out of the help listings. It
still runs normally, and `!help <name>` still shows its own page:

```py
@bot.command(hidden=True)
async def reload(ctx: commands.Context):
    """Owner-only maintenance command."""
```

To hide every command of a cog, pass `command_attrs` in the class statement.
A command that sets `hidden=False` itself stays visible:

```py
class Admin(commands.Cog, command_attrs=dict(hidden=True)):
    @commands.command()
    async def purge_cache(self, ctx: commands.Context):
        ...
```

`commands.DefaultHelpCommand(show_hidden=True)` lists hidden commands too, and
`commands.DefaultHelpCommand(command_attrs={"hidden": True})` hides the help
command itself.

## Gateway data events

Every Gateway dispatch also has an `on_<gateway_event_name>_data` listener. The
name uses the lowercased Gateway event name, and its single argument is the
original decoded payload dictionary. For example, `MESSAGE_REACTION_ADD` maps
to `on_message_reaction_add_data`:

```py
@bot.event
async def on_message_reaction_add_data(data: dict):
    print(data["message_id"], data["user_id"], data["emoji"])

@bot.event
async def on_reaction_add(reaction: fluxer.Reaction, user: fluxer.User):
    print(user.id, reaction.count)
```

`on_reaction_add` receives the updated reaction and user when the message is
cached. `on_raw_reaction_add` continues to receive a reaction event object even
when the message is not cached. The data listener always receives the original
Gateway payload, including fields not represented by either event object.
Data listeners also work for events without a modeled callback, and
`await bot.wait_for("message_reaction_add_data")` waits for the next payload.
