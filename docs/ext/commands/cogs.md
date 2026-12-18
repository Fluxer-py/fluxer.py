---
icon: lucide/puzzle
---

# Cogs and extensions

A [Cog][fluxer.ext.commands.Cog] is a class that groups commands, event
listeners and shared state. An extension is a Python module with a `setup`
function that adds cogs or commands to the bot, and can be loaded, unloaded and
reloaded while the bot runs. Both work like the equivalent: `add_cog()` and
`load_extension()` are coroutines.

## Defining a cog

Subclass `commands.Cog`. Commands use `@commands.command()` (or
`@commands.group()`), and listeners use
[@commands.Cog.listener()][fluxer.ext.commands.Cog.listener]:

```py
import fluxer
from fluxer.ext import commands

class Greetings(commands.Cog):
    """Say hello."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.greeted: set[int] = set()

    @commands.command()
    async def hello(self, ctx: commands.Context, *, member: fluxer.GuildMember | None = None):
        member = member or ctx.author
        await ctx.send(f"Hello {member.mention}!")

    @commands.Cog.listener()
    async def on_member_join(self, member: fluxer.GuildMember):
        self.greeted.add(member.id)

    @commands.Cog.listener("on_message")
    async def log_message(self, message: fluxer.Message):
        ...
```

Command callbacks take `self`, then the context (usually named `ctx`), then the
command's own parameters.

`Cog.listener()` needs the parentheses (without them it raises `TypeError`),
and the method must be `async def`. Without a name, the method name picks the
event. A cog listener runs alongside every other handler for the same event; it
doesn't replace them.

Names starting with `cog_` or `bot_` are kept for the cog's special methods
(`cog_load`, `cog_check`, `bot_check`, ...), so a command or listener method
named that way raises `TypeError` when the class is defined. Give the method
another name and pass the command name instead:
`@commands.command(name="bot_info")` on `async def info(...)`.
A subclass that redefines a command or listener method replaces the parent's.

The cog's [qualified_name][fluxer.ext.commands.Cog.qualified_name] is its class
name, and its [description][fluxer.ext.commands.Cog.description] is the class
docstring, which the help command shows.

### Default command settings

Pass `command_attrs` in the class statement to give every command of the cog
default settings. A command that sets the same option itself keeps its own
value:

```py
class Admin(commands.Cog, command_attrs={"hidden": True}):
    ...
```

## Adding and removing cogs

[Bot.add_cog][fluxer.ext.commands.Bot.add_cog] and
[Bot.remove_cog][fluxer.ext.commands.Bot.remove_cog] are coroutines:

```py
await bot.add_cog(Greetings(bot))

cog = bot.get_cog("Greetings")
await bot.remove_cog("Greetings")
```

`add_cog()` copies every command and binds it to the cog instance, checks every
name and alias, awaits `cog_load()`, then registers the commands and listeners.
It raises `ValueError` if a cog with the same name is loaded, and
`CommandRegistrationError` if a command name or alias is already taken.
`remove_cog()` takes the cog's name and returns the removed cog, or `None`.

[Bot.cogs][fluxer.ext.commands.Bot.cogs] maps names to the loaded cogs.
[Cog.get_commands][fluxer.ext.commands.Cog.get_commands],
[Cog.walk_commands][fluxer.ext.commands.Cog.walk_commands] and
[Cog.get_listeners][fluxer.ext.commands.Cog.get_listeners] list what a cog
defines.

## Async setup and cleanup

Override [cog_load][fluxer.ext.commands.Cog.cog_load] for async setup and
[cog_unload][fluxer.ext.commands.Cog.cog_unload] for cleanup:

```py
class Stats(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.db = await open_database()

    async def cog_unload(self):
        await self.db.close()
```

`cog_load()` runs before anything of the cog is registered: if it raises,
`add_cog()` raises the same error and nothing is added, so the cog can be added
again later. `cog_unload()` runs at the end of `remove_cog()`, after the
commands, listeners and global checks are removed; if it raises, the cog stays
removed and `remove_cog()` raises the error.

## Error handling

Override [cog_command_error][fluxer.ext.commands.Cog.cog_command_error] to
handle errors from the cog's commands. It runs after the command's own
`@command.error` handler and before `on_command_error`:

```py
class Music(commands.Cog):
    async def cog_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if isinstance(error, commands.UserInputError):
            await ctx.send(f"Usage: {ctx.prefix}{ctx.command.qualified_name} {ctx.command.signature}")
```

A local handler defined in the cog class receives `self` too:

```py
    @commands.command()
    async def play(self, ctx, url: str):
        ...

    @play.error
    async def play_error(self, ctx, error):
        ...
```

The bot's `on_command_error` still runs for every error. See
[Error handling](errors.md) for the full order.

## Checks

Override [cog_check][fluxer.ext.commands.Cog.cog_check] to run a check before
every command of the cog, and
[bot_check][fluxer.ext.commands.Cog.bot_check] or
[bot_check_once][fluxer.ext.commands.Cog.bot_check_once] to add a global check
for as long as the cog is loaded:

```py
class Moderation(commands.Cog):
    def cog_check(self, ctx):
        return ctx.guild is not None
```

[Checks in cogs](checks.md#checks-in-cogs) has the details.

## Hooks

Override [cog_before_invoke][fluxer.ext.commands.Cog.cog_before_invoke] and
[cog_after_invoke][fluxer.ext.commands.Cog.cog_after_invoke] to run code around
every command of the cog. A command's own hooks can be methods too; they get
`self` like the command:

```py
class Admin(commands.Cog):
    async def cog_before_invoke(self, ctx: commands.Context):
        log.info("%s used %s", ctx.author.id, ctx.command.qualified_name)

    async def cog_after_invoke(self, ctx: commands.Context):
        if ctx.command_failed:
            log.warning("%s failed", ctx.command.qualified_name)

    @commands.command()
    async def purge(self, ctx: commands.Context, amount: int):
        ...

    @purge.before_invoke
    async def purge_lock(self, ctx: commands.Context):
        ...
```

For each command the hooks run in this order: the command's hook, the cog's,
then the bot's [Bot.before_invoke][fluxer.ext.commands.Bot.before_invoke] hook,
and the same order after the callback. After hooks run even when the command
fails. See [Hooks](commands.md#hooks).

## Extensions

An extension is a module with a `setup` function that receives the bot. It may
be a coroutine, and usually adds a cog:

```py title="cogs/greetings.py"
from fluxer.ext import commands

class Greetings(commands.Cog):
    ...

async def setup(bot: commands.Bot):
    await bot.add_cog(Greetings(bot))

async def teardown(bot: commands.Bot):   # optional
    ...
```

Load extensions by their dotted module name:

```py
await bot.load_extension("cogs.greetings")
await bot.reload_extension("cogs.greetings")
await bot.unload_extension("cogs.greetings")
```

- [load_extension][fluxer.ext.commands.Bot.load_extension] imports the
  module and calls `setup`. If `setup` raises, everything it registered is
  removed again. `package=` resolves a relative name such as `".greetings"`.
- [unload_extension][fluxer.ext.commands.Bot.unload_extension] removes the
  cogs, commands and listeners defined in the module (and its submodules),
  calls the optional `teardown`, and drops the module from `sys.modules`.
- [reload_extension][fluxer.ext.commands.Bot.reload_extension] unloads, then
  loads the module again from disk.

[Bot.extensions][fluxer.ext.commands.Bot.extensions] maps names to the loaded
modules. The errors are
[ExtensionAlreadyLoaded][fluxer.ext.commands.ExtensionAlreadyLoaded],
[ExtensionNotLoaded][fluxer.ext.commands.ExtensionNotLoaded],
[ExtensionNotFound][fluxer.ext.commands.ExtensionNotFound],
[NoEntryPointError][fluxer.ext.commands.NoEntryPointError] (no `setup`) and
[ExtensionFailed][fluxer.ext.commands.ExtensionFailed] (`setup` raised; the
exception is in `original`).

## Loading at startup

Load extensions in [setup_hook][fluxer.Client.setup_hook]. It runs once after
login and before the Gateway connects:

```py
class MyBot(commands.Bot):
    async def setup_hook(self):
        await self.load_extension("cogs.greetings")
        await self.add_cog(Admin(self))

bot = MyBot(command_prefix="!")
bot.run(token)
```

Don't wait for READY in `setup_hook` (for example with `wait_until_ready()`):
it would never arrive. To load every module in a folder, see
[search_directory()][fluxer.utils.search_directory] on the
[Utilities](../../guide/utilities.md#extensions) page.

A reload command for the owner:

```py
@bot.command()
@commands.is_owner()
async def reload(ctx, name: str):
    try:
        await bot.reload_extension(f"cogs.{name}")
    except commands.ExtensionError as error:
        await ctx.send(f"Failed: {error}")
    else:
        await ctx.send(f"Reloaded `{name}`")
```

## Things to know

- If `reload_extension()` fails to load the new code, the extension stays
  unloaded. The equivalent restores the old version instead.
- `load_extension()` only turns a `ModuleNotFoundError` into
  `ExtensionNotFound`, and that includes a missing import inside your module.
  Any other error raised while importing the module, such as a `SyntaxError`,
  propagates unchanged rather than as `ExtensionFailed`.
- `add_cog()` has no `override` argument and no guild options.
- `setup` may be a regular function as well as a coroutine.
- A cog can listen to `on_command_error` with `Cog.listener()`, which also
  stops the bot's default error logging.
