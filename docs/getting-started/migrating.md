---
icon: lucide/arrow-right-left
---

# Coming from discord.py

fluxer.py follows discord.py 2.x closely: the class names, method names, keyword
arguments and event names are the same wherever Fluxer has the same feature. Most
bots move over by changing imports and removing the parts Fluxer doesn't have.

Elsewhere in these docs and in the API reference, "the equivalent" always
means the discord.py counterpart: "the equivalent name for `is_announcement`"
is the name discord.py uses, and "unlike the equivalent" marks a difference
from discord.py. Longer comparisons sit in "Coming from discord.py" boxes.

## Imports

```py
import fluxer
from fluxer.ext import commands, tasks
```

`fluxer.Bot` and `fluxer.Cog` are the same objects as `commands.Bot` and
`commands.Cog`, so both spellings work.

```py
bot = commands.Bot(command_prefix="!")   # no intents argument

@bot.command()
async def ping(ctx: commands.Context):
    await ctx.reply("Pong!")

bot.run(TOKEN)
```

## What stays the same

- `Client`, `Bot`, `setup_hook`, `run()` and `start()`.
- Events and their arguments (`on_message`, `on_member_join`, `on_raw_reaction_add`, ...),
  `@bot.event`, `@bot.listen()` and `bot.wait_for()`. See [Events](../guide/events.md).
- `fluxer.ext.commands`: commands, groups, cogs, async `load_extension`, checks,
  cooldowns, converters, the help command and the error handler order.
- `fluxer.ext.tasks.loop`.
- `Embed`, `File`, `AllowedMentions`, `Colour`, `Object`, `Asset`, `PermissionOverwrite`.
- `utils.format_dt`, `utils.utcnow`, `utils.escape_markdown` and friends.

## What is different

### One channel class

Every channel is a [`Channel`][fluxer.Channel]: text, voice, categories,
announcement channels, forums, threads and DMs. `TextChannel`, `VoiceChannel`,
`Thread`, `ForumChannel` and the other names still import from `fluxer.channel`,
but they are aliases of `Channel`, so `isinstance(channel, TextChannel)` is true for
any channel. Check the type instead:

```py
if channel.type == fluxer.ChannelType.GUILD_VOICE:
    ...
if channel.is_thread:
    ...
```

See [Channels](../guide/channels.md).

### Members are `GuildMember`

`fluxer.member.Member` is an alias of [`GuildMember`][fluxer.GuildMember]. A
member still works wherever a user is expected.

### No intents

Fluxer has no gateway intents. Remove `intents=` from your client; passing it only
raises a `DeprecationWarning`. To receive fewer events, list them in
`ignored_events=` (for example `["TYPING_START"]`); see
[Presence](../guide/presence.md#intents-and-event-filtering). The member cache is
controlled by `cache_members=` instead; see [Caching](../guide/caching.md).

### `on_ready` fires earlier

`on_ready` fires as soon as Fluxer sends Ready, before the guilds arrive. Each
guild then fires `on_guild_available`. If your `on_ready` reads guild data, move
that code to `on_guild_available`. Details on the [Events](../guide/events.md) page.

### Fluxer-only features

Some things exist only on Fluxer, for example link channels
(`Guild.create_link_channel()`), forum post data, thread search, and the
`on_<event>_data` events that pass every raw gateway payload. They are marked as
Fluxer extras in the guide and the reference.

## Not available

Fluxer has no counterpart for these, so fluxer.py doesn't have them:

- Slash commands, application commands, hybrid commands and interactions
  (`app_commands`, `Bot.tree`, `Context.interaction`, `Context.defer`).
- Buttons, select menus, modals and views (discord.py's `ui` package).
- Polls, scheduled events, stage channels, AutoMod, onboarding, welcome screens,
  soundboards, widgets, templates, integrations, SKUs and entitlements.
- The `view=`, `poll=` and `silent=` arguments of `send()`.

Prefix commands are the way to build commands on Fluxer.

!!! tip "Paginated menus"
    For paginated embeds, the companion `fluxer-ext-menus` package ports
    discord.py's menus extension. It uses reactions, as the original did.
