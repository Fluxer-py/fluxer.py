---
icon: lucide/circle-help
---

# The help command

Every [Bot][fluxer.ext.commands.Bot] comes with a `help` command that lists
your commands and shows the details of one. This page covers where its text
comes from, how to configure or remove it, and how to write your own by
subclassing [HelpCommand][fluxer.ext.commands.HelpCommand]. Commands and cogs
themselves are covered in [Commands](commands.md) and [Cogs](cogs.md). For
exact signatures, see the [API reference](../../api/ext/commands/help.md).

## The default help command

Unless you say otherwise, the bot uses
[DefaultHelpCommand][fluxer.ext.commands.DefaultHelpCommand], which sends a
code block. It understands four forms:

| Invocation | Shows |
| --- | --- |
| `!help` | The bot's description and every visible command, grouped by cog |
| `!help Music` | A cog: its description and its commands (cog names are case-sensitive) |
| `!help tag` | A group: its details and its subcommands |
| `!help tag create` | A single command or subcommand |

Cog names are matched before command names. An unknown name gets a reply such as
`No command called "foo" found.`

From inside a command, [Context.send_help][fluxer.ext.commands.Context.send_help]
shows the same output without the user typing `help`:

```py
@bot.command()
async def tag(ctx: commands.Context, name: str | None = None):
    if name is None:
        await ctx.send_help("tag")    # same as "!help tag"
        return
    ...
```

`send_help` joins its arguments with spaces, so pass names, not objects:
`ctx.send_help(ctx.command.qualified_name)`.

## Where help text comes from

The help command reads these attributes of each command:

- `help`: the full text, shown by `!help <command>`. It defaults to the
  callback's docstring.
- `brief`: the one-line text shown in command lists. Without it, the first
  line of `help` is used ([Command.short_doc][fluxer.ext.commands.Command.short_doc]).
- `description`: text shown above the usage line in `!help <command>`.
- `hidden`: leave the command out of the lists.

```py
@bot.command(brief="Kick a member", description="Moderation")
async def kick(ctx: commands.Context, member: fluxer.Member, *, reason: str | None = None):
    """Kick a member from the server.

    The reason is shown in the audit log.
    """
    ...

@bot.command(hidden=True)
async def debug(ctx: commands.Context):
    ...
```

The usage line is built from the prefix, the parent groups, the aliases and
[Command.signature][fluxer.ext.commands.Command.signature]: required
parameters in angle brackets and optional ones in square brackets, for example
`!kick <member> [reason]`.

The text at the top of `!help` is the bot's `description`, and a cog's
description is its class docstring:

```py
bot = commands.Bot(command_prefix="!", description="A bot for the Example server.")

class Music(commands.Cog):
    """Play music in voice channels."""
```

A cog's `command_attrs` sets these attributes for all its commands, for
example `class Admin(commands.Cog, command_attrs={"hidden": True})`. See the
warning under [Writing your own](#writing-your-own) before relying on it.

## Configuring the built-in help commands

Pass a help command instance to `Bot`, or assign one to
[Bot.help_command][fluxer.ext.commands.Bot.help_command] later:

```py
bot = commands.Bot(
    command_prefix="!",
    help_command=commands.DefaultHelpCommand(
        no_category="Other",
        dm_help=None,            # DM the help only when it's long
        dm_help_threshold=1500,
    ),
)
```

[MinimalHelpCommand][fluxer.ext.commands.MinimalHelpCommand] is the other
built-in format: plain Markdown with bold headings instead of a code block, and
command names on one line.

```py
bot.help_command = commands.MinimalHelpCommand()
```

Options shared by every help command:

| Option | Default | Meaning |
| --- | --- | --- |
| `show_hidden` | `False` | List hidden commands too |
| `verify_checks` | `True` | Leave out commands whose checks fail for the author. `None` checks only in guilds, `False` never |
| `command_attrs` | `{}` | Settings of the `help` command itself, such as `name`, `aliases`, `hidden`, `brief` or `help` |

Options of `DefaultHelpCommand` and `MinimalHelpCommand`:

| Option | Default | Meaning |
| --- | --- | --- |
| `sort_commands` | `True` | Sort commands by name |
| `dm_help` | `False` | `True` sends help to the author's DMs, `None` only when longer than `dm_help_threshold` |
| `dm_help_threshold` | `1000` | Characters above which `dm_help=None` switches to DMs |
| `no_category` | `"No Category"` | Heading for commands that belong to no cog |
| `commands_heading` | `"Commands:"` / `"Commands"` | Heading above the command list in cog and group help |
| `paginator` | a new [Paginator][fluxer.ext.commands.Paginator] | Splits the output into messages |

`DefaultHelpCommand` also takes `width` (80, longer lines are cut with `...`)
and `indent` (2). `MinimalHelpCommand` also takes `aliases_heading`
(`"Aliases:"`).

To rename the command or add an alias:

```py
bot.help_command = commands.DefaultHelpCommand(
    command_attrs={"name": "commands", "aliases": ["h"], "brief": "List commands"},
)
```

To show `help` among a cog's commands instead of under "No Category", set
[HelpCommand.cog][fluxer.ext.commands.HelpCommand.cog]. Removing that cog sets
it back to `None`.

```py
class Meta(commands.Cog):
    def __init__(self, bot):
        super().__init__(bot)
        bot.help_command.cog = self
```

## Removing the help command

Pass `help_command=None`, or set it to `None` later. The `help` name is then
free for your own command:

```py
bot = commands.Bot(command_prefix="!", help_command=None)

@bot.command()
async def help(ctx: commands.Context):
    await ctx.send("See https://example.com/commands")
```

With no help command, `ctx.send_help()` does nothing and returns `None`.

## Writing your own

Subclass [HelpCommand][fluxer.ext.commands.HelpCommand] and override the
`send_*_help` methods you need. The base versions send nothing.

| Method | Called for |
| --- | --- |
| `send_bot_help(mapping)` | `!help` |
| `send_cog_help(cog)` | `!help CogName` |
| `send_group_help(group)` | `!help group` |
| `send_command_help(command)` | `!help command` |

Inside them, `self.context` is the invocation's
[Context][fluxer.ext.commands.Context], and these helpers are available:

- [filter_commands][fluxer.ext.commands.HelpCommand.filter_commands] drops
  hidden commands and, depending on `verify_checks`, commands the author can't
  run. Pass `sort=True` to sort by name.
- [get_command_signature][fluxer.ext.commands.HelpCommand.get_command_signature]
  returns the usage line, such as `!tag [create|new] <name>`.
- [get_destination][fluxer.ext.commands.HelpCommand.get_destination] returns
  where to send: the invoking channel by default.
- `clean_prefix` is the prefix with a bot mention shown as `@name`, and
  `invoked_with` the name or alias help was called with.

The bot copies your help command for every invocation by calling the
constructor again with the same arguments. Anything you set in `__init__` from
its arguments survives; attributes you set on the instance afterwards don't.
If you override `__init__`, pass the options on to `super().__init__(**options)`.

### Sending embeds

This help command sends one embed per request. [Embed][fluxer.Embed] is
covered in [Embeds and files](../../guide/embeds-files.md).

```py
import fluxer
from fluxer.ext import commands

class EmbedHelp(commands.HelpCommand):
    def __init__(self, **options):
        options.setdefault("command_attrs", {"brief": "Show this message"})
        super().__init__(**options)

    async def send_bot_help(self, mapping):
        embed = fluxer.Embed(title="Commands", description=self.context.bot.description, color=0x5865F2)
        visible = await self.filter_commands(self.context.bot.commands, sort=True)
        by_cog = {}
        for command in visible:
            name = command.cog.qualified_name if command.cog else "Other"
            by_cog.setdefault(name, []).append(f"`{command.name}`")
        for name, names in by_cog.items():
            embed.add_field(name=name, value=" ".join(names), inline=False)
        embed.set_footer(text=f"Type {self.clean_prefix}{self.invoked_with} <command> for details")
        await self.get_destination().send(embed=embed)

    async def send_cog_help(self, cog):
        commands_in_cog = [c for c in self.context.bot.commands if c.cog is cog]
        visible = await self.filter_commands(commands_in_cog, sort=True)
        embed = fluxer.Embed(title=cog.qualified_name, description=cog.description or None)
        for command in visible:
            embed.add_field(name=self.get_command_signature(command), value=command.short_doc or "-", inline=False)
        await self.get_destination().send(embed=embed)

    async def send_command_help(self, command):
        embed = fluxer.Embed(title=self.get_command_signature(command), description=command.help or None)
        if command.aliases:
            embed.add_field(name="Aliases", value=", ".join(command.aliases))
        await self.get_destination().send(embed=embed)

    async def send_group_help(self, group):
        embed = fluxer.Embed(title=self.get_command_signature(group), description=group.help or None)
        for command in await self.filter_commands(group.commands, sort=True):
            embed.add_field(name=command.name, value=command.short_doc or "-", inline=False)
        await self.get_destination().send(embed=embed)

bot = commands.Bot(command_prefix="!", help_command=EmbedHelp())
```

Embeds have size limits (25 fields, 1,024 characters per field value; see
[Embeds and files](../../guide/embeds-files.md#things-to-know)). A bot with
many commands should split the list over several embeds or messages.

!!! warning "Use the bot's commands, not `cog.get_commands()`"
    [Cog.get_commands][fluxer.ext.commands.Cog.get_commands] returns the
    commands defined on the cog class, not the copies the bot registered. Those
    have `cog` set to `None` and don't have the cog's `command_attrs` applied,
    so a command hidden through `command_attrs={"hidden": True}` still shows.
    The `mapping` passed to `send_bot_help` is built the same way. Filter
    `self.context.bot.commands` by `command.cog` instead, as above. The
    built-in `!help CogName` output has the same problem; set `hidden=True` on
    each command if it must stay out of cog help.

### Sending help somewhere else

Override `get_destination` to send everything to the author's DMs, for
example. `send_error_message` uses it too.

```py
class DMHelp(commands.MinimalHelpCommand):
    def get_destination(self):
        return self.context.author
```

`DefaultHelpCommand` and `MinimalHelpCommand` already do this with
`dm_help=True`.

### Hidden commands and checks

`filter_commands` is where `show_hidden` and `verify_checks` apply. If you
build lists yourself without it, hidden commands and commands the author can't
run are shown. To show hidden commands only to the bot owner, decide in
`prepare_help_command`, which runs before every request:

```py
class OwnerAwareHelp(commands.DefaultHelpCommand):
    async def prepare_help_command(self, ctx, command=None):
        self.show_hidden = await ctx.bot.is_owner(ctx.author)
        await super().prepare_help_command(ctx, command)
```

Keep the `super()` call when subclassing the built-in formats: theirs clears
the paginator.

### Error messages

Override [command_not_found][fluxer.ext.commands.HelpCommand.command_not_found]
and [subcommand_not_found][fluxer.ext.commands.HelpCommand.subcommand_not_found]
to change the wording, and
[send_error_message][fluxer.ext.commands.HelpCommand.send_error_message] to
change how it's sent. They may be plain functions or coroutines. The name the
user typed has its mentions removed first.

```py
class FriendlyHelp(commands.DefaultHelpCommand):
    def command_not_found(self, string):
        return f"I don't know a command called `{string}`."

    async def send_error_message(self, error):
        await self.get_destination().send(embed=fluxer.Embed(description=error, color=0xE74C3C))
```

Errors raised while running help (a failed check on `help`, a failed send) go
to [on_command_error](errors.md) like any other command. Override
[on_help_command_error][fluxer.ext.commands.HelpCommand.on_help_command_error]
to handle them on the help command itself; it is only installed when you
override it.

### Checks on the help command

[add_check][fluxer.ext.commands.HelpCommand.add_check] adds a check to the
`help` command itself. It takes a function of the context, not a check
decorator such as `commands.guild_only()`:

```py
def in_guild(ctx: commands.Context) -> bool:
    return ctx.guild is not None

bot.help_command.add_check(in_guild)
```

A check that returns `False` raises `CheckFailure`, which goes to
[on_command_error](errors.md).

## Things to know

- There is no `usage=` setting. The usage line always comes from the
  callback's parameters, and the signature shows only `<name>` or `[name]`:
  no default values and no `...` for variadic parameters, unlike the equivalent.
- There are no parameter descriptions (`commands.parameter`), so the built-in
  formats have no "Arguments" section and no `show_parameter_descriptions` or
  `arguments_heading` options.
- `Context.send_help` takes names only. `ctx.send_help(ctx.command)` looks up
  the command object's text form and reports "No command called ... found".
  It also skips the checks on the `help` command.
- A cog's `description` is its own class docstring. A parent class's docstring
  isn't inherited.
- The default [Paginator][fluxer.ext.commands.Paginator] makes pages of up to
  2,000 characters. Fluxer instances allow longer messages
  (`max_message_length`, 4,000 by default), so you can pass
  `paginator=commands.Paginator(max_size=4000)` to send fewer messages.
- Help sent to DMs fails if the author doesn't accept DMs from the bot. Handle
  the resulting error in [on_command_error](errors.md).
