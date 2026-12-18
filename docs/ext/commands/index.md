---
icon: lucide/square-terminal
---

# fluxer.ext.commands

`fluxer.ext.commands` is a prefix command framework built on top of
[Client][fluxer.Client]. It reads commands from messages, splits and converts
their arguments, runs checks and cooldowns, and reports errors in one place. It
works like the equivalent `ext.commands`, so most bots port with few changes. For
exact signatures, see the [API reference](../../api/ext/commands/bot.md).

## A minimal bot

```py
import fluxer
from fluxer.ext import commands

bot = commands.Bot(command_prefix="!")

@bot.command()
async def ping(ctx: commands.Context):
    await ctx.reply("Pong!")

@bot.command()
async def add(ctx: commands.Context, a: float, b: float):
    await ctx.send(f"{a} + {b} = {a + b}")

bot.run("your_bot_token")
```

`!ping` replies "Pong!" and `!add 2 3.5` sends `2.0 + 3.5 = 5.5`.
`fluxer.Bot` is the same class as `commands.Bot`. [Bot][fluxer.ext.commands.Bot]
has everything [Client][fluxer.Client] has, so `@bot.event`, `bot.listen()`,
`setup_hook` and `wait_for()` work as usual.

`command_prefix` can be a string, a list of strings, or a function that picks
the prefix per message. [Quick Start](../../getting-started/quick-start.md#command-prefixes)
covers custom and per-guild prefixes and
[when_mentioned_or][fluxer.ext.commands.when_mentioned_or].

## How a message becomes a command

For every message received from the Gateway, the bot:

1. Fires `on_message` for your listeners.
2. Calls [Bot.process_commands][fluxer.ext.commands.Bot.process_commands] on its
   own, in a separate task. Messages whose author is a bot are skipped.
3. [Bot.get_context][fluxer.ext.commands.Bot.get_context] finds the longest
   matching prefix, skips any spaces after it, and looks up the next word among
   the command names and aliases.
4. [Bot.invoke][fluxer.ext.commands.Bot.invoke] fires `on_command`, runs the
   checks, cooldown and argument conversion, then the callback. Errors go to
   `on_command_error`; success fires `on_command_completion`.

Unlike the equivalent, you don't call `process_commands` from your
`on_message`. Defining `on_message` with `@bot.event` doesn't stop commands
from running either.

!!! warning
    Don't call `await bot.process_commands(message)` from an `on_message`
    listener. The bot already does it, so every command would run twice.

To skip commands for some messages (a blocked channel, a maintenance mode),
override `process_commands` in a subclass:

```py
class MyBot(commands.Bot):
    async def process_commands(self, message: fluxer.Message) -> None:
        if message.channel_id in blocked_channels:
            return
        await super().process_commands(message)
```

Call `process_commands` yourself only for messages that didn't come from the
Gateway, for example ones you fetched.

<div class="grid cards" markdown>

-   :lucide-terminal:{ .lg .middle } __[Commands](commands.md)__

    ---

    Defining commands, parameters, groups, the context, cooldowns and command events.

-   :lucide-repeat:{ .lg .middle } __[Converters](converters.md)__

    ---

    Type annotations, model converters, `Greedy` and custom converters.

-   :lucide-shield-check:{ .lg .middle } __[Checks](checks.md)__

    ---

    Deciding who can run a command: roles, permissions, owners and custom checks.

-   :lucide-puzzle:{ .lg .middle } __[Cogs and extensions](cogs.md)__

    ---

    Grouping commands and listeners in classes, and loading them from modules.

-   :lucide-life-buoy:{ .lg .middle } __[Help command](help-command.md)__

    ---

    The built-in help command and writing your own.

-   :lucide-circle-x:{ .lg .middle } __[Error handling](errors.md)__

    ---

    `on_command_error`, local error handlers and the error hierarchy.

-   :lucide-book-marked:{ .lg .middle } __[API reference](../../api/ext/commands/bot.md)__

    ---

    Every class, decorator and error in `fluxer.ext.commands`.

</div>

## Things to know

- Fluxer has no slash commands or interactions, so there is no `app_commands`,
  `hybrid_command` or `Bot.tree`. Every command is a prefix command.
- There are no intents to enable for message content: the bot receives message
  text without extra setup.
- `Bot(...)` reads `case_insensitive`, `owner_id` and `owner_ids` from its extra
  keyword arguments, and passes a few cache and sharding options to `Client`.
  Any other keyword argument is ignored without an error, so a typo such as
  `case_insensitve=True` does nothing.
- Spaces between the prefix and the command name are skipped, so `! ping` works
  too. The equivalent only allows that with `strip_after_prefix=True`.
- Command cooldowns are local to your bot process and unrelated to Fluxer's HTTP
  rate limits, which fluxer.py handles for you.
