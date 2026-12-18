---
icon: lucide/shield-check
---

# Checks

A check decides whether a command may run. It receives the
[Context][fluxer.ext.commands.Context] and returns `True` to allow the command,
or `False` (or raises an error) to stop it. Failed checks are reported to the
error handlers covered in [Error handling](errors.md). Cooldowns and
max concurrency also stop commands, but they are on the
[Commands](commands.md) page.

## Built-in checks

Stack the decorators on a command. Every check must pass:

```py
@bot.command()
@commands.guild_only()
@commands.has_permissions(kick_members=True)
@commands.bot_has_permissions(kick_members=True)
async def kick(ctx, member: fluxer.GuildMember, *, reason: str | None = None):
    await member.kick(reason=reason)
```

| Decorator | Passes when |
| --- | --- |
| [guild_only()][fluxer.ext.commands.guild_only] | `ctx.guild` is not `None` |
| [dm_only()][fluxer.ext.commands.dm_only] | `ctx.guild` is `None` |
| [is_nsfw()][fluxer.ext.commands.is_nsfw] | the cached channel is marked NSFW |
| [is_owner()][fluxer.ext.commands.is_owner] | [Bot.is_owner][fluxer.ext.commands.Bot.is_owner] returns `True` for the author |
| [has_role(item)][fluxer.ext.commands.has_role] | the author has the role |
| [has_any_role(*items)][fluxer.ext.commands.has_any_role] | the author has one of the roles |
| [bot_has_role(item)][fluxer.ext.commands.bot_has_role] | the bot has the role |
| [bot_has_any_role(*items)][fluxer.ext.commands.bot_has_any_role] | the bot has one of the roles |
| [has_permissions(**perms)][fluxer.ext.commands.has_permissions] | the author has the permissions in this channel |
| [has_guild_permissions(**perms)][fluxer.ext.commands.has_guild_permissions] | the author has the permissions guild-wide |
| [bot_has_permissions(**perms)][fluxer.ext.commands.bot_has_permissions] | the bot has the permissions in this channel |
| [bot_has_guild_permissions(**perms)][fluxer.ext.commands.bot_has_guild_permissions] | the bot has the permissions guild-wide |

Roles are given as an `int` ID, or as a string holding the exact role name or
its ID:

```py
@commands.has_role("Moderator")
@commands.has_any_role(123456789012345678, "Admin")
```

Permissions use the lowercase [Permissions][fluxer.Permissions] names. `True`
means "must have" and `False` means "must not have". The channel versions apply
the channel's permission overwrites; the guild versions ignore them. The guild
owner and administrators have every permission, so they pass every `True`
requirement and fail every `False` one.

```py
@commands.has_permissions(manage_messages=True, mention_everyone=False)
```

!!! warning "Which error you get"
    Most built-in checks raise a plain
    [CheckFailure][fluxer.ext.commands.CheckFailure], not the specific subclass
    the equivalent uses. `is_owner()` doesn't raise `NotOwner`, `has_role()` doesn't
    raise `MissingRole`, `guild_only()` doesn't raise `NoPrivateMessage`, and so
    on. The four permission checks raise
    [MissingPermissions][fluxer.ext.commands.MissingPermissions], including
    `bot_has_permissions()` and `bot_has_guild_permissions()` (never
    `BotMissingPermissions`). Write handlers against these types, or raise the
    specific errors from [your own checks](#custom-checks).

## Owners

`is_owner()` asks [Bot.is_owner][fluxer.ext.commands.Bot.is_owner]. Set the
owners when you create the bot:

```py
bot = commands.Bot(command_prefix="!", owner_id=123456789012345678)
# or several
bot = commands.Bot(command_prefix="!", owner_ids={1111, 2222})
```

Without `owner_id` or `owner_ids`, only the bot's own account counts as an
owner. Unlike the equivalent, fluxer.py doesn't look up the application owner, so
`is_owner()` blocks everyone until you set one of these.

## Custom checks

[commands.check()][fluxer.ext.commands.check] turns any predicate into a
decorator. The predicate can be a regular function or a coroutine:

```py
def in_channel(channel_id: int):
    def predicate(ctx: commands.Context) -> bool:
        return ctx.message.channel_id == channel_id
    return commands.check(predicate)

@bot.command()
@in_channel(123456789012345678)
async def roll(ctx):
    ...
```

A predicate that returns a false value raises `CheckFailure` with a generic
message. To tell the user why, raise a
[CommandError][fluxer.ext.commands.CommandError] subclass yourself; it reaches
the error handlers as is. This also gives you the specific errors that the
built-in checks don't raise:

```py
def owner_only():
    async def predicate(ctx: commands.Context) -> bool:
        if not await ctx.bot.is_owner(ctx.author):
            raise commands.NotOwner("Only the bot owner can do this.")
        return True
    return commands.check(predicate)

def staff_only(role_id: int):
    async def predicate(ctx: commands.Context) -> bool:
        member = await ctx.fetch_author()
        if not isinstance(member, fluxer.GuildMember):
            raise commands.NoPrivateMessage("This command only works in a guild.")
        if role_id not in member.roles:   # a list of role IDs
            raise commands.MissingRole("You need the Staff role.")
        return True
    return commands.check(predicate)
```

Any other exception raised in a predicate is wrapped in
[CommandInvokeError][fluxer.ext.commands.CommandInvokeError].

Checks can also be added and removed at runtime with
[Command.add_check][fluxer.ext.commands.Command.add_check] and
[Command.remove_check][fluxer.ext.commands.Command.remove_check].

### Any of several checks

[check_any()][fluxer.ext.commands.check_any] passes when at least one of its
predicates passes. Errors raised by the predicates are ignored. Pass plain
predicate functions:

```py
async def is_owner(ctx):
    return await ctx.bot.is_owner(ctx.author)

def is_guild_owner(ctx):
    return ctx.guild is not None and ctx.guild.owner_id == ctx.author.id

@bot.command()
@commands.check_any(is_owner, is_guild_owner)
async def config(ctx):
    ...
```

!!! warning
    Don't pass the built-in check decorators to `check_any()`, as you would with
    the equivalent (`check_any(commands.is_owner(), ...)`). fluxer.py's decorators
    are not predicates, so the combined check always passes. When every
    predicate fails, `check_any()` raises a plain `CheckFailure`, not
    `CheckAnyFailure`.

## Global checks

A global check applies to every command. Register it with
[Bot.check][fluxer.ext.commands.Bot.check] or
[Bot.add_check][fluxer.ext.commands.Bot.add_check]:

```py
@bot.check
def no_blocked_users(ctx: commands.Context) -> bool:
    return ctx.author.id not in blocked_users
```

Regular global checks run together with each command's own checks, so they
apply to subcommands too, and the help command uses them to hide commands the
user can't run.

[Bot.check_once][fluxer.ext.commands.Bot.check_once] (or
`add_check(func, call_once=True)`) registers a check that runs once per
message, before the command is prepared:

```py
@bot.check_once
async def not_in_maintenance(ctx):
    return not bot.maintenance
```

Remove either kind with
[Bot.remove_check][fluxer.ext.commands.Bot.remove_check], passing
`call_once=True` for a `check_once` check. A failing global check raises
`CheckFailure`.

## Checks in cogs

Override [cog_check][fluxer.ext.commands.Cog.cog_check] to guard every
command and subcommand of a cog. It runs after the global checks and before
each command's own checks, and the help command uses it to hide the cog's
commands from users who can't run them:

```py
class Admin(commands.Cog):
    async def cog_check(self, ctx):
        return await ctx.bot.is_owner(ctx.author)

    @commands.command()
    async def reload(self, ctx, extension: str):
        await ctx.bot.reload_extension(extension)
```

A cog can also add global checks. While it is loaded,
[bot_check][fluxer.ext.commands.Cog.bot_check] works like a
[Bot.check][fluxer.ext.commands.Bot.check] check and
[bot_check_once][fluxer.ext.commands.Cog.bot_check_once] like a
[Bot.check_once][fluxer.ext.commands.Bot.check_once] check. Both guard every
command of the bot, not only the cog's, and are removed with the cog:

```py
class Blocklist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.blocked: set[int] = set()

    def bot_check_once(self, ctx):
        return ctx.author.id not in self.blocked
```

All three can be plain methods or coroutines. Returning `False` raises
`CheckFailure`; raise a `CommandError` subclass of your own for a more specific
error.

## Groups

With the default `invoke_without_command=False`, a group's checks run before
any of its subcommands, so one check on the group guards them all:

```py
@bot.group()
@commands.has_permissions(manage_guild=True)   # protects every subcommand
async def settings(ctx):
    ...

@settings.command()
async def prefix(ctx, new: str):
    ...
```

With `invoke_without_command=True`, a matched subcommand runs without the
group's checks. Put the checks on each subcommand then, or use a global check.
See [Groups and subcommands](commands.md#groups-and-subcommands).

## Things to know

- The role and permission checks fetch the member, the guild's roles, and for
  the permission checks the guild and channel too, over HTTP on every
  invocation. They don't use the cache, so they cost API requests and count
  toward Fluxer's rate limits.
- In a thread, the channel permission checks (`has_permissions()`,
  `bot_has_permissions()`) ignore the parent channel's overwrites, because
  threads have none of their own. The result equals the guild-wide check. See
  [Thread permissions](../../guide/threads.md#thread-permissions).
- In a direct message, the role and permission checks fail with
  `CheckFailure`.
- `guild_only()` and `dm_only()` look at `ctx.guild`, which is `None` when the
  guild isn't cached. In that case `guild_only()` fails and `dm_only()` passes,
  even in a guild.
- `is_nsfw()` also fails when the channel isn't cached.
- An unknown permission name, such as `has_permissions(kick_member=True)`,
  raises `ValueError` when the check runs, reported as `CommandInvokeError`.
- Checks run in order (global, then `cog_check`, then the command's own) and
  stop at the first one that fails.
- `fluxer.has_role` and `fluxer.has_permission` are older shortcuts kept for
  compatibility. Prefer the `commands` checks. See the
  [Checks reference](../../api/ext/commands/checks.md).
