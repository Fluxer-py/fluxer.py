---
icon: lucide/repeat
---

# Converters

Command arguments arrive as text. A type annotation on a parameter tells the
bot how to convert that text: to a number, a member, a role, or anything your
own converter returns. This page covers the built-in conversions, ranges, the
model converters, `Greedy` and custom converters. Splitting the message into
arguments is described on the [Commands](commands.md#parameters) page; every
converter is listed in the
[API reference](../../api/ext/commands/converters.md).

## Basic types

```py
@bot.command()
async def repeat(ctx: commands.Context, times: int, loud: bool, text: str):
    for _ in range(times):
        await ctx.send(text.upper() if loud else text)
```

| Annotation | Accepts | Fails with |
| --- | --- | --- |
| none, `str` | Any text, unchanged. | Never fails. |
| `int` | Whole numbers, such as `42`, `-5` or `+7`. | [BadArgument][fluxer.ext.commands.BadArgument] |
| `float` | Anything `float()` accepts, such as `2`, `-1.5` or `1e3`. | `BadArgument` |
| `bool` | `yes`, `y`, `true`, `t`, `1`, `on`, `enable` and `no`, `n`, `false`, `f`, `0`, `off`, `disable`, in any case. | [BadBoolArgument][fluxer.ext.commands.BadBoolArgument] |

`int` takes the number as written, so a mention such as `<@123>` fails. To
take an ID or a mention, annotate the parameter with
[IDConverter][fluxer.ext.commands.IDConverter] or a model type.

## Ranges

`commands.Range[type, minimum, maximum]` limits an `int` or `float` to a range,
or the length of a `str`. Both limits are inclusive, either can be `None`, and
leaving out the maximum means there is none:

```py
import random

@bot.command()
async def roll(ctx: commands.Context, sides: commands.Range[int, 2, 100] = 6):
    await ctx.send(str(random.randint(1, sides)))

@bot.command()
async def rename(ctx: commands.Context, *, name: commands.Range[str, 1, 32]):
    ...
```

| Annotation | Accepts |
| --- | --- |
| `Range[int, 1, 10]` | Whole numbers from 1 to 10. |
| `Range[int, 10]` | Whole numbers of at least 10. |
| `Range[float, None, 1.0]` | Numbers of at most 1.0. |
| `Range[str, 3, 20]` | Text from 3 to 20 characters long. |

Text that isn't a number raises `BadArgument`, and a value outside the range
raises [RangeError][fluxer.ext.commands.RangeError], whose `value`, `minimum`
and `maximum` say what was wrong. Type checkers read the annotation as the plain
type, so `sides` above is an `int`. `Range` works inside `Optional`, `Union`
and `Greedy`. See [Range][fluxer.ext.commands.converter.Range] in the API
reference.

## Optional, Union and Literal

`Union` tries each type from left to right and uses the first that converts.
If none does, it raises
[BadUnionArgument][fluxer.ext.commands.BadUnionArgument], whose `errors`
holds each type's error:

```py
@bot.command()
async def info(ctx: commands.Context, target: fluxer.Role | fluxer.GuildMember):
    ...
```

`Literal` accepts only the listed values. Each value is converted with its own
type, so `Literal["add", "remove", 1]` accepts `add`, `remove` and `1`, and
raises `BadArgument` otherwise:

```py
from typing import Literal

@bot.command()
async def queue(ctx: commands.Context, action: Literal["add", "remove", "list"]):
    ...
```

`Optional[T]` (or `T | None`) gives `None` when the argument doesn't convert,
instead of an error. Give it a default as well: with no argument at all, an
`Optional` parameter without a default still raises
[MissingRequiredArgument][fluxer.ext.commands.MissingRequiredArgument].

!!! warning
    A failed `Optional` conversion uses up the argument. With
    `async def cmd(ctx, count: int | None = None, *, text: str)`,
    `!cmd hello world` gives `count=None` and `text="world"`; with the equivalent
    the word is left for the next parameter. Also, `Optional[A | B]` and
    `A | B | None` only try `A`. To accept several types, leave `None` out of
    the `Union`.

## Model converters

Annotate a parameter with a model and the matching converter looks it up:

```py
@bot.command()
@commands.guild_only()
async def whois(ctx: commands.Context, member: fluxer.GuildMember):
    await ctx.send(f"{member.display_name} has {len(member.roles)} roles")
```

| Annotation | Converter | Accepts | Looks up |
| --- | --- | --- | --- |
| `fluxer.User` | [UserConverter][fluxer.ext.commands.UserConverter] | ID or mention | Fetches the user. |
| `fluxer.GuildMember` | [MemberConverter][fluxer.ext.commands.MemberConverter] | ID or mention | Fetches the member of the current guild. |
| `fluxer.Guild` | [GuildConverter][fluxer.ext.commands.GuildConverter] | ID | The cache, then a fetch. |
| `fluxer.Channel` | [TextChannelConverter][fluxer.ext.commands.TextChannelConverter] | ID or `<#id>` | Fetches the channel. |
| `fluxer.Role` | [RoleConverter][fluxer.ext.commands.RoleConverter] | ID or `<@&id>` | Fetches the guild's roles. |
| `fluxer.Message` | [MessageConverter][fluxer.ext.commands.MessageConverter] | Message ID | Fetches the message from the current channel. |
| `fluxer.Emoji` | [EmojiConverter][fluxer.ext.commands.EmojiConverter] | The emoji (`<:name:id>`), its ID or its name | Fetches the guild's emojis. |
| `fluxer.PartialEmoji` | [PartialEmojiConverter][fluxer.ext.commands.PartialEmojiConverter] | `<:name:id>`, `<a:name:id>` or any other text | Nothing. Other text becomes a Unicode emoji, without checking it is one. |
| `fluxer.Invite` | [InviteConverter][fluxer.ext.commands.InviteConverter] | Invite code or link | Fetches the invite with [Client.fetch_invite][fluxer.Client.fetch_invite]. |
| `fluxer.Colour` | [ColourConverter][fluxer.ext.commands.ColourConverter] | `#rrggbb`, `0xrrggbb`, `rrggbb`, `rgb(r, g, b)` | Nothing. |

Use these converter classes as the annotation directly, as there's no model
annotation for them:

| Annotation | Accepts | Result |
| --- | --- | --- |
| [ThreadConverter][fluxer.ext.commands.ThreadConverter] | ID, `<#id>` or exact name | A cached active thread of the current guild. |
| [clean_content][fluxer.ext.commands.clean_content] | Any text | The text with user, role, `@everyone` and `@here` mentions made harmless. |

```py
@bot.command()
async def quote(ctx: commands.Context, message: fluxer.Message):
    await ctx.send(f"> {message.content}")

@bot.command()
async def echo(ctx: commands.Context, *, text: commands.clean_content(escape_markdown=True)):
    await ctx.send(text)
```

A lookup that fails raises a `BadArgument` subclass:
[MemberNotFound][fluxer.ext.commands.MemberNotFound],
[UserNotFound][fluxer.ext.commands.UserNotFound],
[ChannelNotFound][fluxer.ext.commands.ChannelNotFound],
[RoleNotFound][fluxer.ext.commands.RoleNotFound],
[EmojiNotFound][fluxer.ext.commands.EmojiNotFound],
[BadInviteArgument][fluxer.ext.commands.BadInviteArgument] and so on.
`MemberConverter` and `RoleConverter` raise a plain `BadArgument` outside a
guild. See [Error handling](errors.md).

## Greedy

`commands.Greedy[T]` converts as many arguments as it can and gives a list.
It stops at the first argument that doesn't convert, which is left for the
next parameter. The list can be empty:

```py
@bot.command()
async def kick(
    ctx: commands.Context,
    members: commands.Greedy[fluxer.GuildMember],
    *,
    reason: str = "No reason given",
):
    for member in members:
        await member.kick(reason=reason)
```

`!kick @a @b spamming` kicks both members with the reason `spamming`.

## Custom converters

### Functions

Any other callable is called with the argument text. Its return value is the
converted value, and any exception it raises becomes a `BadArgument`:

```py
def lowercase(argument: str) -> str:
    return argument.lower()

def percentage(argument: str) -> float:
    return float(argument.rstrip("%")) / 100

@bot.command()
async def tag(ctx: commands.Context, name: lowercase, share: percentage = 1.0):
    ...
```

The function is not awaited, so it must be a normal function. Use a
`Converter` class for anything that needs `await` or the context.

### Converter classes

Subclass [Converter][fluxer.ext.commands.Converter] and implement
`convert(ctx, argument)`. Raise `BadArgument` when the text isn't valid, so the
error reaches `on_command_error` as a user-input error:

```py
class Duration(commands.Converter):
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}

    async def convert(self, ctx: commands.Context, argument: str) -> int:
        amount, unit = argument[:-1], argument[-1:]
        if not amount.isdigit() or unit not in self.units:
            raise commands.BadArgument(f"{argument!r} is not a duration like 10m")
        return int(amount) * self.units[unit]

@bot.command()
async def remind(ctx: commands.Context, delay: Duration, *, text: str):
    ...
```

Annotate with the class (it is created with no arguments) or with an instance
when the converter takes settings, as `clean_content(escape_markdown=True)`
does. To extend a built-in converter, subclass it and call
`await super().convert(ctx, argument)`.

## Things to know

- Most model converters don't search by name. Members, users, roles, channels
  and guilds are found by ID or mention only, and most are fetched over HTTP on
  every use rather than read from the cache. Only `ThreadConverter` and
  `EmojiConverter` match names.
- `UserConverter`, `MemberConverter` and the other ID-based converters don't
  check the mention type, so `<@&123>` passed for a member is read as the ID
  `123`.
- `TextChannelConverter` doesn't check the channel's type or guild.
  `VoiceChannelConverter`, `CategoryChannelConverter` and
  `ForumChannelConverter` are aliases of it, since Fluxer has one channel
  model.
- `BadUnionArgument.param` is the `inspect.Parameter` that failed, so
  `error.param.name` gives its name.
- `BadUnionArgument` is a `UserInputError` but not a `BadArgument`.
- There is no `FlagConverter`, `commands.parameter()` or `Annotated`
  support, and no converters for attachments or message links.
