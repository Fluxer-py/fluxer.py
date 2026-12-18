---
icon: lucide/wrench
---

# Utilities

`fluxer.utils` holds small helpers for times, snowflakes, Markdown and
mentions, much like the equivalent `utils` module but smaller. This page also
covers [`Object`][fluxer.Object]. Every helper is listed in the
[Utilities reference](../api/utilities.md); logging setup is on the
[Logging](logging.md) page.

## Times

[`utcnow()`][fluxer.utils.utcnow] returns the current time as an aware UTC
`datetime`. Use it instead of `datetime.utcnow()`, which is naive:

```py
from fluxer.utils import utcnow

embed = fluxer.Embed(title="Report", timestamp=utcnow())
```

[`parse_time()`][fluxer.utils.parse_time] turns an ISO 8601 string from a
Fluxer payload into an aware `datetime`, and returns `None` for `None` or an
empty string. It reads Fluxer's `...Z` suffix on Python 3.10 too:

```py
from fluxer.utils import parse_time

when = parse_time("2026-08-31T09:14:02.000Z")
```

Models already parse their timestamps, so you mostly need this for raw
payloads, such as those from [raw events](../api/raw-events.md) or the
low-level `HTTPClient`.

## Timestamp markup

[`format_dt()`][fluxer.utils.format_dt] builds `<t:...>` markup, which each
reader sees in their own time zone and language:

```py
from datetime import timedelta
from fluxer.utils import format_dt, utcnow

ends = utcnow() + timedelta(hours=2)
await ctx.send(f"The poll closes {format_dt(ends, 'R')} ({format_dt(ends, 'f')})")
```

It takes a `datetime` or a Unix timestamp in seconds. The styles are:

| Style | Shows |
| --- | --- |
| `t` / `T` | Short / long time |
| `d` / `D` | Short / long date |
| `f` / `F` | Short / long date and time (`f` is the default) |
| `s` / `S` | Short / long numeric date and time |
| `R` | Relative time, such as "in 2 hours" |

A naive `datetime` is taken as local time, so pass aware datetimes.

## Snowflakes

A Fluxer ID encodes when the object was created, counted from Fluxer's epoch
(2015-01-01, [`FLUXER_EPOCH`][fluxer.utils.FLUXER_EPOCH] in milliseconds).
Models expose it as `created_at`, and
[`snowflake_to_datetime()`][fluxer.utils.snowflake_to_datetime] decodes a bare
ID:

```py
print(message.created_at, member.created_at)

from fluxer.utils import snowflake_to_datetime
print(snowflake_to_datetime(1234567890123456789))
```

[`datetime_to_snowflake()`][fluxer.utils.datetime_to_snowflake] goes the other
way and returns the lowest ID for a moment. Use it where an API only takes IDs,
such as the `before` and `after` bounds of `history()`:

```py
from datetime import timedelta
from fluxer.utils import datetime_to_snowflake, utcnow

an_hour_ago = datetime_to_snowflake(utcnow() - timedelta(hours=1))
async for message in channel.history(after=an_hour_ago, limit=100):
    ...
```

Both functions are also importable from `fluxer` directly.

## Object

[`Object`][fluxer.Object] stands in for a model when you only know its ID. It
has `id` and `created_at`, and two `Object`s with the same ID are equal:

```py
user = fluxer.Object(user_id)
await ctx.send(
    f"<@{user_id}> was warned",
    allowed_mentions=fluxer.AllowedMentions(users=[user]),
)
```

Use it where a method reads only the ID it's given, such as the `users` and
`roles` of [`AllowedMentions`][fluxer.AllowedMentions]. Methods that need more
than an ID still need the real model.

## Markdown

[`escape_markdown()`][fluxer.utils.escape_markdown] backslash-escapes
formatting characters so user text shows as typed, and
[`remove_markdown()`][fluxer.utils.remove_markdown] strips them:

```py
from fluxer.utils import escape_markdown, remove_markdown

escape_markdown("**hi** _there_")        # \*\*hi\*\* \_there\_
remove_markdown("**hi** ~~there~~")      # hi there
```

Both leave URLs alone by default, so underscores in links survive; pass
`ignore_links=False` to change that. `escape_markdown(text, as_needed=True)`
escapes only characters that would actually format something, such as a `*`
with a closing `*`.

## Mentions

[`escape_mentions()`][fluxer.utils.escape_mentions] puts a zero-width space
after the `@` of `@everyone`, `@here`, and user and role mentions, so echoing
user text can't ping anyone. Channel mentions are left alone:

```py
from fluxer.utils import escape_mentions

await ctx.send(escape_mentions(text))
```

To stop pings without changing the text, use
[`AllowedMentions`](overview.md#allowed-mentions) instead. In commands, the
[`clean_content`][fluxer.ext.commands.clean_content] converter escapes mentions
for you, and can also escape or remove Markdown:

```py
@bot.command()
async def echo(ctx, *, text: commands.clean_content(escape_markdown=True)):
    await ctx.send(text)
```

## Extensions

[`search_directory()`][fluxer.utils.search_directory] yields the dotted module
names in a folder, recursively, ready for `load_extension()`:

```py
from fluxer.utils import search_directory

class MyBot(commands.Bot):
    async def setup_hook(self):
        for name in search_directory("cogs"):   # "cogs.admin", "cogs.fun", ...
            await self.load_extension(name)
```

The path must be inside the current working directory.

## Things to know

- There is no `utils.get()` or `utils.find()`. Use `next()` instead:
  `role = next((r for r in guild.roles if r.name == "Staff"), None)`.
- There is no `oauth_url()`, `resolve_invite()`, `resolve_template()` or
  `remove_mentions()` helper, and no `sleep_until()` or `as_chunks()`.
  `Client.fetch_invite()` takes an invite link as well as a code.
- `escape_mentions()` doesn't replace mentions with names; the mentions still
  show, they just don't ping.
- `escape_markdown()` and `remove_markdown()` work with patterns, not a
  Markdown parser, so they can touch characters meant literally.
- `format_dt()` and `datetime_to_snowflake()` treat a naive `datetime` as local
  time, while `parse_time()` treats a string without an offset as UTC.
- The `<t:...>` markup and its styles aren't described in the Fluxer docs; they
  follow the Fluxer client.
- [`ExponentialBackoff`][fluxer.backoff.ExponentialBackoff] gives growing,
  randomised delays for retry loops in your own code: call `delay()` before
  each retry and `reset()` after a success.
