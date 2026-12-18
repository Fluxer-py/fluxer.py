---
icon: lucide/terminal
---

# Commands

A command is a coroutine that runs when a message starts with the bot's prefix
followed by the command's name. This page covers defining commands and their
parameters, groups, the [Context][fluxer.ext.commands.Context], cooldowns and
command events. How arguments are turned into objects is on the
[Converters](converters.md) page, and who may run a command is on
[Checks](checks.md).

## Defining a command

Decorate a coroutine with `@bot.command()`. The command takes the function's
name unless you pass `name=`, and `aliases=` adds other names it answers to:

```py
@bot.command(name="hello", aliases=["hi", "hey"])
async def hello_command(ctx: commands.Context):
    """Say hello."""
    await ctx.send(f"Hello, {ctx.author.display_name}!")
```

`!hello`, `!hi` and `!hey` all run it. Names are matched exactly, so `!Hello`
doesn't work unless the bot was created with `case_insensitive=True`.

The decorator also takes these settings:

| Setting | Meaning |
| --- | --- |
| `name` | The command name. Defaults to the function name. |
| `aliases` | Other names for the command. |
| `help` | The long help text. Defaults to the docstring. |
| `brief` | The short text shown in the help listing. Defaults to the first line of `help`. |
| `description` | Text shown above the signature on the command's help page. |
| `hidden` | Leave the command out of help listings. |
| `enabled` | Set to `False` to disable the command. |

[commands.command][fluxer.ext.commands.command] creates a
[Command][fluxer.ext.commands.Command] without registering it. Use it in
[cogs](cogs.md), or add the command yourself with
[add_command][fluxer.ext.commands.GroupMixin.add_command]:

```py
@commands.command()
async def ping(ctx: commands.Context):
    await ctx.reply("Pong!")

bot.add_command(ping)
```

Registering a name or alias that is already taken raises
[CommandRegistrationError][fluxer.ext.commands.CommandRegistrationError].
[get_command][fluxer.ext.commands.GroupMixin.get_command] finds a command by
name or alias (`bot.get_command("tag create")` reaches a subcommand), and
[remove_command][fluxer.ext.commands.GroupMixin.remove_command] removes it.

## Parameters

The first parameter of the callback (after `self` in a cog) always receives the
context, whatever it's called; `ctx` is the usual name. Every parameter after it
is filled from the message. Arguments are split
on whitespace, and quotes group words into one argument:

```py
@bot.command()
async def greet(ctx: commands.Context, name: str, times: int = 1):
    await ctx.send(" ".join([f"Hi {name}!"] * times))
```

| Message | Result |
| --- | --- |
| `!greet Alice` | `name="Alice"`, `times=1` |
| `!greet Alice 3` | `name="Alice"`, `times=3` |
| `!greet "Alice Smith" 2` | `name="Alice Smith"`, `times=2` |
| `!greet` | [MissingRequiredArgument][fluxer.ext.commands.MissingRequiredArgument] |

A parameter with a default is optional. Annotations pick the conversion: see
[Converters](converters.md).

### Keeping the rest of the message

A keyword-only parameter (after a bare `*`) receives the rest of the message as
one argument, quotes included:

```py
@bot.command()
async def say(ctx: commands.Context, *, text: str):
    await ctx.send(text)
```

`!say hello   there` sends `hello   there`. Without a default, an empty rest
raises `MissingRequiredArgument`.

### Variable arguments

`*args` collects every remaining argument, each converted with the annotation:

```py
@bot.command()
async def total(ctx: commands.Context, *numbers: float):
    await ctx.send(str(sum(numbers)))
```

`!total 1 2.5 3` sends `6.5`. With no arguments, `numbers` is an empty tuple.

!!! note
    Extra arguments are ignored. `!greet Alice 3 4 5` runs with `times=3`;
    [TooManyArguments][fluxer.ext.commands.TooManyArguments] is never raised.

## Groups and subcommands

A group is a command with subcommands. Create one with `@bot.group()` and add
subcommands with `@<group>.command()`:

```py
@bot.group(invoke_without_command=True)
async def tag(ctx: commands.Context):
    await ctx.send("Usage: !tag create <name> | !tag delete <name>")

@tag.command()
async def create(ctx: commands.Context, name: str):
    await ctx.send(f"Created tag {name}")

@tag.command(aliases=["remove"])
async def delete(ctx: commands.Context, name: str):
    await ctx.send(f"Deleted tag {name}")
```

`invoke_without_command` decides what runs:

| `invoke_without_command` | `!tag create news` | `!tag` or `!tag unknown` |
| --- | --- | --- |
| `True` | Only `create`. The group's checks and callback are skipped. | The group's callback. |
| `False` (default) | The group's checks, then its callback, then `create`. | The group's callback. |

So with `True`, `!tag` above shows the usage line and `!tag create news` runs
only `create`. Use the default `False` when the group should guard or set up
every subcommand; its checks then protect all of them. Inside the group's
callback, `ctx.invoked_subcommand`
is the subcommand about to run (or `None`), and `ctx.subcommand_passed` is the
word that was typed after the group name:

```py
@bot.group()
@commands.has_permissions(manage_guild=True)   # guards every subcommand
async def settings(ctx: commands.Context):
    if ctx.invoked_subcommand is None:
        await ctx.send("Usage: !settings prefix <new>")

@settings.command()
async def prefix(ctx: commands.Context, new: str):
    ...
```

Groups nest, and a subcommand's
[qualified_name][fluxer.ext.commands.Command.qualified_name] includes its
parents (`"tag create"`), [full_parent_name][fluxer.ext.commands.Command.full_parent_name]
is the parents' part (`"tag"`), and
[parents][fluxer.ext.commands.Command.parents] and
[root_parent][fluxer.ext.commands.Command.root_parent] return the group objects.
In a subcommand, `ctx.invoked_parents` lists the group names that were typed
(`["tag"]`).

## The context

Every command receives a [Context][fluxer.ext.commands.Context] as `ctx`. It
holds the message and everything about the invocation:

| Attribute | What it is |
| --- | --- |
| `ctx.bot` | The bot. |
| `ctx.message` | The message that triggered the command. |
| `ctx.author` | `message.author`: a `GuildMember` when the payload or cache has one, otherwise a `User`. |
| `ctx.guild` | The guild, or `None` in DMs or when the guild isn't cached. |
| `ctx.channel` | The channel, or `None` when it isn't cached. |
| `ctx.prefix` | The prefix that matched. |
| `ctx.invoked_with` | The name or alias the user typed. |
| `ctx.command` | The [Command][fluxer.ext.commands.Command] being run. |
| `ctx.cog` | The command's cog, or `None`. |
| `ctx.args`, `ctx.kwargs` | The arguments the callback was called with. |
| `ctx.command_failed` | Whether the command raised. |
| `ctx.invoked_subcommand`, `ctx.subcommand_passed`, `ctx.invoked_parents` | Group details; see [Groups and subcommands](#groups-and-subcommands). |

[send][fluxer.ext.commands.Context.send] posts in the same channel and
[reply][fluxer.ext.commands.Context.reply] replies to the invoking message.
Both take the same options as [Message.reply][fluxer.Message.reply]
(`embed`, `files`, `allowed_mentions`, `mention_author`, ...):

```py
await ctx.send("Done.")
await ctx.reply("Pong!", mention_author=False)
```

When you need the author as a member even if it isn't cached, use
[fetch_author][fluxer.ext.commands.Context.fetch_author]:

```py
member = await ctx.fetch_author()  # a GuildMember in guilds, a User in DMs
```

[send_help][fluxer.ext.commands.Context.send_help] shows the help command, for
the whole bot or for one command (`await ctx.send_help("tag", "create")`).

### Calling another command

[Context.invoke][fluxer.ext.commands.Context.invoke] calls another command's
callback directly. Checks, cooldowns, hooks and argument conversion are skipped,
so pass already converted values. The cog is passed for you when the command
belongs to one:

```py
@bot.command()
async def hi(ctx: commands.Context):
    await ctx.invoke(bot.get_command("greet"), "there", 2)
```

### Running a command again

[Context.reinvoke][fluxer.ext.commands.Context.reinvoke] runs the command again
with the arguments the user typed. Checks, cooldowns, concurrency limits and
`enabled=False` are skipped, and errors are raised to you instead of going to
the error handlers. It fits in an error handler, for example to let the owner
skip cooldowns:

```py
@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.CommandOnCooldown):
        if await bot.is_owner(ctx.author):
            await ctx.reinvoke()
            return
    ...
```

- `restart=True` (the default) starts again from the top-level command, so a
  subcommand's parent groups run again. `restart=False` runs only `ctx.command`,
  reading its arguments again from the start.
- `call_hooks=True` also runs the before-invoke and after-invoke hooks.
- The context's parsing state (`invoked_with`, `invoked_parents`,
  `invoked_subcommand`, ...) is put back afterwards.

## Hidden and disabled commands

`hidden=True` keeps a command out of the help listings, but it still runs and
`!help <name>` still shows it. `enabled=False` blocks the command:
invoking it raises [DisabledCommand][fluxer.ext.commands.DisabledCommand], and
so does [Command.can_run][fluxer.ext.commands.Command.can_run], before any check
runs. Help listings that verify checks leave disabled commands out. Both can be
changed at runtime:

```py
bot.get_command("ping").enabled = False
```

## Cooldowns

[cooldown][fluxer.ext.commands.cooldown] limits how often a command can be used:
`rate` uses every `per` seconds, counted per bucket. The window starts with the
first use.

```py
@bot.command()
@commands.cooldown(1, 30, commands.BucketType.user)
async def daily(ctx: commands.Context):
    await ctx.send("Here is your daily reward.")
```

[BucketType][fluxer.ext.commands.BucketType] decides what shares a bucket:

| Bucket | One bucket per |
| --- | --- |
| `default` | The whole bot. |
| `user` | Author. |
| `guild` | Guild. All DMs share one bucket. |
| `channel` | Channel. |
| `member` | Author in each guild. |

Using a command on cooldown raises
[CommandOnCooldown][fluxer.ext.commands.CommandOnCooldown]. Read the wait from
`error.retry_after`:

```py
@daily.error
async def daily_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send(f"Try again in {error.retry_after:.0f}s.")
```

The cooldown is used before arguments are converted, so a use that fails on a
bad argument still counts. Cooldowns live in the bot process, are reset on
restart, and have nothing to do with Fluxer's HTTP rate limits.

## Max concurrency

[max_concurrency][fluxer.ext.commands.max_concurrency] limits how many
invocations of a command run at the same time in each bucket. Extra
invocations raise
[MaxConcurrencyReached][fluxer.ext.commands.MaxConcurrencyReached], or wait
for a free slot with `wait=True`:

```py
@bot.command()
@commands.max_concurrency(1, commands.BucketType.guild, wait=True)
async def backup(ctx: commands.Context):
    ...
```

The slot is taken after the checks pass and given back when the command
finishes, including when it fails on a cooldown, a bad argument or an error in
the callback.

## Hooks

Hooks run code just before and after a command's callback, once the checks,
cooldown and argument conversion have passed. There are three levels, run in
this order:

1. The command's own hook:
   [Command.before_invoke][fluxer.ext.commands.Command.before_invoke] /
   [after_invoke][fluxer.ext.commands.Command.after_invoke], or the
   [commands.before_invoke][fluxer.ext.commands.before_invoke] /
   [commands.after_invoke][fluxer.ext.commands.after_invoke] decorators.
2. The cog's [cog_before_invoke][fluxer.ext.commands.Cog.cog_before_invoke] /
   [cog_after_invoke][fluxer.ext.commands.Cog.cog_after_invoke], for commands in
   a cog ([Cogs](cogs.md#hooks)).
3. The bot's [Bot.before_invoke][fluxer.ext.commands.Bot.before_invoke] /
   [after_invoke][fluxer.ext.commands.Bot.after_invoke].

After hooks run even when the callback raises; check `ctx.command_failed`.

```py
async def record_usage(ctx: commands.Context):
    log.info("%s used %s", ctx.author.id, ctx.command.qualified_name)

@bot.command()
@commands.before_invoke(record_usage)   # share one hook between commands
async def backup(ctx: commands.Context):
    ...

@backup.after_invoke
async def backup_done(ctx: commands.Context):
    await ctx.send("Backup failed." if ctx.command_failed else "Backup done.")

@bot.after_invoke
async def count_uses(ctx: commands.Context):
    stats[ctx.command.qualified_name] += 1
```

`Bot.before_invoke` and `Bot.after_invoke` each hold one hook; registering a
second replaces the first.

## Command events

The bot dispatches three events around every command. They are documented in
the [events reference](../../api/events.md#on_command).

```py
@bot.listen()
async def on_command(ctx: commands.Context):
    print(f"{ctx.author} ran {ctx.invoked_with}")

@bot.listen()
async def on_command_completion(ctx: commands.Context):
    print(f"{ctx.command.qualified_name} finished")
```

- `on_command` fires when a command is found, before its checks run.
- `on_command_completion` fires when the command finished without raising.
- `on_command_error` fires when it failed. See [Error handling](errors.md).

These are ordinary events, so `@bot.event` and `bot.listen()` both work. The
bot runs commands by itself for every message, so an `on_message` handler
doesn't need to call `process_commands` and must not: see
[How a message becomes a command](index.md#how-a-message-becomes-a-command).

## Things to know

- There is no `commands.parameter()`, `FlagConverter`, `hybrid_command` or
  slash commands. Defaults go in the function signature. For limits on numbers
  and text length, see [Ranges](converters.md#ranges).
- [Command][fluxer.ext.commands.Command] reads only the settings in the table
  above. Others the equivalent accepts, such as `usage`, `ignore_extra`,
  `rest_is_raw`, `cooldown_after_parsing` and `extras`, are ignored without an
  error.
- `Bot(...)` likewise ignores keyword arguments it doesn't know, so a typo such
  as `case_insensitve=True` does nothing. `strip_after_prefix` isn't needed:
  spaces after the prefix are always skipped.
- `BucketType` has no `category` or `role` buckets, and there is no
  `dynamic_cooldown`, `Command.reset_cooldown()` or `Command.is_on_cooldown()`.
- `CommandOnCooldown.cooldown` holds the command's cooldown mapping, not a
  `Cooldown`, so it has no `rate` or `per`. Use `retry_after`.
- `Context` has no `me`, `clean_prefix`, `typing()` or `voice_client`. In a
  group callback, `ctx.command` is the group.
- `ctx.reinvoke(restart=False)` reads the command's arguments again from the
  start. Unlike the equivalent, it doesn't continue from where parsing stopped,
  which would usually fail with `MissingRequiredArgument`. `reinvoke()` also
  returns what the command returns.
