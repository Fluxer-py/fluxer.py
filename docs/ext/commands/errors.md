---
icon: lucide/circle-x
---

# Error handling

When a command fails, whether a check stops it, an argument doesn't convert or
the callback raises, the bot reports a
[CommandError][fluxer.ext.commands.CommandError] to your error handlers instead
of crashing. This page covers where errors go and which ones fluxer.py raises
today. The full class list is in the
[errors reference](../../api/ext/commands/errors.md).

## Where errors go

For a failed command, the handlers run in this order:

1. The command's local handler, registered with
   [@command.error][fluxer.ext.commands.Command.error].
2. The cog's [cog_command_error][fluxer.ext.commands.Cog.cog_command_error],
   if the command is in a cog that overrides it.
3. Every `on_command_error` listener, and the bot's own
   [on_command_error][fluxer.ext.commands.Bot.on_command_error] method.

Every step runs. A local handler doesn't stop the cog handler or
`on_command_error`, like the equivalent. A `CommandNotFound` for an unknown
command name has no command, so it only reaches step 3.

Without any handler, the default `Bot.on_command_error` logs the error with its
traceback. It stays quiet when the command has a local handler, its cog
overrides `cog_command_error`, or any `on_command_error` listener is
registered.

## A global handler

Register `on_command_error` like any event, with `@bot.event`, `bot.listen()`
or `Cog.listener()`. It receives the context and the error:

```py
@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.CommandNotFound):
        return
    if ctx.command is not None and ctx.command.has_error_handler():
        return   # the command's own handler dealt with it

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.reply(f"Missing argument: `{error.param.name}`")
    elif isinstance(error, commands.BadArgument):
        await ctx.reply(str(error))
    elif isinstance(error, commands.MissingPermissions):
        await ctx.reply("Missing permissions: " + ", ".join(error.missing_permissions))
    elif isinstance(error, commands.CheckFailure):
        await ctx.reply("You can't use this command here.")
    elif isinstance(error, commands.CommandOnCooldown):
        await ctx.reply(f"Slow down! Try again in {error.retry_after:.1f}s.")
    elif isinstance(error, commands.MaxConcurrencyReached):
        await ctx.reply("This command is already running.")
    elif isinstance(error, commands.DisabledCommand):
        await ctx.reply("This command is disabled.")
    elif isinstance(error, commands.CommandInvokeError):
        log.exception("Command %s failed", ctx.command, exc_info=error.original)
        await ctx.reply("Something went wrong.")
    else:
        log.exception("Unhandled command error", exc_info=error)
```

Order matters: `MissingPermissions` is a `CheckFailure`, so test it first.

To replace the default handler instead of adding a listener, override the
method in a subclass:

```py
class MyBot(commands.Bot):
    async def on_command_error(self, context, exception):
        ...
```

Listeners receive every error, including the ones a local or cog handler
already dealt with, so skip those yourself as above. `@bot.event` adds a
handler rather than replacing one, so registering `on_command_error` twice runs
both.

## Local handlers

A local handler only sees errors from its own command:

```py
@bot.command()
async def ban(ctx, member: fluxer.GuildMember):
    ...

@ban.error
async def ban_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.MemberNotFound):
        await ctx.reply("I can't find that member.")
```

The `*NotFound` errors don't keep the argument as an attribute (the
equivalents have `argument`); it's only in the message, `str(error)`.

In a cog, the handler is a method and takes `self` first. The cog-wide
`cog_command_error` is on the [Cogs](cogs.md#error-handling) page.

[Command.has_error_handler][fluxer.ext.commands.Command.has_error_handler]
tells you whether a command has a local handler, and
[Command.error_handler][fluxer.ext.commands.Command.error_handler] gets, sets or
removes it.

## Errors from the callback

When the callback, a check or a hook raises an exception that isn't a
`CommandError`, it reaches the handlers wrapped in
[CommandInvokeError][fluxer.ext.commands.CommandInvokeError]. The original
exception is in `error.original`:

```py
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandInvokeError):
        original = error.original
        if isinstance(original, fluxer.Forbidden):
            await ctx.reply("I don't have permission to do that.")
        elif isinstance(original, fluxer.HTTPException):
            await ctx.reply(f"Fluxer returned an error ({original.status}).")
```

A `CommandError` raised from the callback isn't wrapped, so you can raise your
own errors and handle them by type:

```py
class NotLinked(commands.CommandError):
    pass

@bot.command()
async def profile(ctx):
    if ctx.author.id not in linked_accounts:
        raise NotLinked("Link your account first with !link.")
    ...
```

## What fluxer.py raises

The [hierarchy](../../api/ext/commands/errors.md#hierarchy) mirrors
the equivalent one, but some classes are defined and never raised by fluxer.py
itself. Handle these:

| Error | Raised when |
| --- | --- |
| [CommandNotFound][fluxer.ext.commands.CommandNotFound] | A prefix matched but no command did |
| [DisabledCommand][fluxer.ext.commands.DisabledCommand] | The command's `enabled` is `False` |
| [CheckFailure][fluxer.ext.commands.CheckFailure] | A global, `check_once` or command check returned a false value; every built-in check except the permission checks |
| [MissingPermissions][fluxer.ext.commands.MissingPermissions] | A permission check failed, for the author or the bot; `missing_permissions` lists the names |
| [CommandOnCooldown][fluxer.ext.commands.CommandOnCooldown] | The cooldown bucket is used up; `retry_after` is in seconds |
| [MaxConcurrencyReached][fluxer.ext.commands.MaxConcurrencyReached] | The concurrency limit is reached and `wait=False` |
| [MissingRequiredArgument][fluxer.ext.commands.MissingRequiredArgument] | A required parameter got no value; `param` is the `inspect.Parameter` |
| [BadArgument][fluxer.ext.commands.BadArgument] and its `*NotFound`, `BadColourArgument`, `BadBoolArgument` and `RangeError` subclasses | A converter failed, or a `Range` value was out of range |
| [BadUnionArgument][fluxer.ext.commands.BadUnionArgument] | Every type in a `Union` failed; `errors` holds each failure |
| [ExpectedClosingQuoteError][fluxer.ext.commands.ExpectedClosingQuoteError], [InvalidEndOfQuotedStringError][fluxer.ext.commands.InvalidEndOfQuotedStringError] | A quoted argument is malformed |
| [CommandInvokeError][fluxer.ext.commands.CommandInvokeError] | Anything else raised by the callback, a check or a hook |

These exist so your own checks and converters can raise them, but fluxer.py
doesn't: `NotOwner`, `MissingRole`, `MissingAnyRole`, `BotMissingRole`,
`BotMissingAnyRole`, `BotMissingPermissions`, `NoPrivateMessage`,
`PrivateMessageOnly`, `NSFWChannelRequired`, `CheckAnyFailure`,
`ConversionError`, `TooManyArguments` and `UnexpectedQuoteError`.

!!! warning
    Built-in checks such as `is_owner()`, `has_role()` and `guild_only()` raise
    a plain `CheckFailure`, so `except`-style branches on `NotOwner`,
    `MissingRole` or `NoPrivateMessage` never match for them. Test for
    `CheckFailure`, or write [custom checks](checks.md#custom-checks) that
    raise the specific error.

A custom converter that raises something other than `BadArgument` produces a
`CommandInvokeError`, not a `ConversionError`.

The extension errors (`ExtensionError` and its subclasses) are raised by
`load_extension()` and friends, not reported to `on_command_error`; see
[Cogs and extensions](cogs.md#extensions).

## Things to know

- `CommandOnCooldown.cooldown` is the command's `CooldownMapping`, not the
  single `Cooldown` bucket the equivalent uses.
- `MaxConcurrencyReached` has no `number` or `per` attributes.
- `str(error)` of a `CommandNotFound` is only the name that was typed. A group
  never raises it for an unknown subcommand: its own callback runs instead.
- Extra arguments are ignored rather than raising `TooManyArguments`.
- After-invoke hooks run even when the command fails, before the error
  handlers. A hook that raises replaces the original error.
- `on_command_completion` fires only for commands that finished without an
  error. `ctx.command_failed` is `True` in error handlers.
- If an error handler raises, the exception goes to
  [on_error][fluxer.Client.on_error], not back to `on_command_error`.
