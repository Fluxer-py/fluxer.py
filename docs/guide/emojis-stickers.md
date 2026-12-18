---
icon: lucide/smile-plus
---

# Emojis and stickers

Custom guild emojis, reactions and guild stickers. Fluxer calls emojis and
stickers "expressions", and both use the same permissions. Reaction events are
listed on the [Events](events.md#messages-and-reactions) page.

## Getting a guild's emojis

`guild.emojis` holds the cached [Emoji][fluxer.Emoji] objects, kept up to date
by the gateway. `guild.fetch_emojis()` asks the API instead, and also fills in
`emoji.user`, the account that uploaded it:

```py
for emoji in guild.emojis:
    print(emoji.name, emoji.id, emoji.animated)

emojis = await guild.fetch_emojis()
party = next((e for e in emojis if e.name == "party"), None)
```

There is no `guild.get_emoji()` or `client.get_emoji()`, so search the list.

`emoji.url` is the image URL, and `emoji.read()`, `emoji.save()` and
`emoji.to_file()` download it, as for any [asset](overview.md#images-and-assets).

## Creating emojis

Fluxer creates emojis in batches of up to 50 with
[Guild.bulk_create_emojis][fluxer.Guild.bulk_create_emojis]. Each item is a dict
with a `name` and a base64 `image` (a `data:` URL prefix is allowed). Use a
one-item list to create a single emoji:

```py
import base64
from pathlib import Path

image = base64.b64encode(Path("party.png").read_bytes()).decode()
result = await guild.bulk_create_emojis([{"name": "party", "image": image}])

for item in result.items:      # raw emoji payloads
    print("created", item["name"], item["id"])
for item in result.failed:     # {"name": ..., "error": ...}
    print("failed", item["name"], item["error"])
```

An item that fails, for example because the guild is full, lands in
`result.failed` and the rest are still created. `result.items` holds raw
payloads, not `Emoji` objects; the new emojis reach `guild.emojis` through the
`on_guild_emojis_update` event.

[Guild.clone_emoji][fluxer.Guild.clone_emoji] copies an emoji from any guild
whose owner enabled cloning (the `CLONE_EMOJI_ENABLED` guild feature). The copy
keeps the original name:

```py
emoji = await guild.clone_emoji(source_emoji_id=1501314428688998182)
```

## Deleting emojis

```py
await emoji.delete(reason="Unused")
```

The emoji must come from a guild (`guild.emojis`, `fetch_emojis()` or
`clone_emoji()`), so that `emoji.guild_id` is set.

!!! note "Renaming"
    Fluxer can rename an emoji, but fluxer.py has no `Emoji.edit()` yet. To
    change the name, delete the emoji and create it again.

## Emojis in messages

`str(emoji)` gives the markup that renders a custom emoji, `<:name:id>` or
`<a:name:id>` for an animated one. Unicode emojis are plain text:

```py
await channel.send(f"Party time {emoji} 🎉")
```

Using an emoji from another guild needs `USE_EXTERNAL_EMOJIS`.
`message.nsfw_emojis` lists the IDs of the custom emojis in a message that
Fluxer marks as explicit.

In a command, annotate a parameter with
[PartialEmojiConverter][fluxer.ext.commands.PartialEmojiConverter] to accept a
Unicode emoji or the `<:name:id>` form from any guild:

```py
@bot.command()
async def react(ctx, emoji: commands.PartialEmojiConverter):
    await ctx.message.add_reaction(emoji)
```

[EmojiConverter][fluxer.ext.commands.EmojiConverter] (or a `fluxer.Emoji`
annotation) looks up an emoji of the current guild, but only by its bare ID.

## Reactions

### Adding and removing

[Message.add_reaction][fluxer.Message.add_reaction] takes a Unicode emoji, a
`:alias:` name, custom emoji markup or a
[PartialEmoji][fluxer.models.reaction.PartialEmoji]:

```py
await message.add_reaction("👍")
await message.add_reaction(":thumbsup:")       # converted to 👍
await message.add_reaction(str(emoji))          # <:party:1501314428688998182>

await message.remove_reaction("👍")             # your own reaction
await message.remove_reaction("👍", user.id)    # someone else's
```

To react without fetching the message first, for example from a raw event,
the client has the same helpers by ID:

```py
await bot.add_reaction(channel_id, message_id, "👍")
await bot.remove_reaction(channel_id, message_id, "👍", user_id)
```

### Reading reactions

`message.reactions` holds one [Reaction][fluxer.Reaction] per emoji, with
`emoji`, `count` and `me` (whether you reacted). `reaction.emoji` is a
`PartialEmoji`; check `is_custom_emoji` or `is_unicode_emoji` (properties, unlike the
equivalent's methods) to tell them apart:

```py
for reaction in message.reactions:
    print(reaction.emoji, reaction.count, reaction.me)
    if reaction.emoji.is_custom_emoji:
        print(reaction.emoji.url)
```

fluxer.py can't yet list the users who reacted with an emoji. There is no
`Reaction.users()`.

### Removing other people's reactions and clearing

```py
await reaction.remove(user.id)          # one user's reaction with this emoji
await reaction.clear()                   # everyone's reactions with this emoji

await message.clear_reaction("👍")       # the same, from the message
await message.clear_reactions()          # every reaction
```

Removing someone else's reaction and clearing only work in a guild channel and
need `MANAGE_MESSAGES`.

!!! warning "Pass a user ID, not a member"
    `Reaction.remove()` and `Message.remove_reaction()` accept a `User` or an
    ID, but not a `GuildMember`. In a guild, the `user` of `on_reaction_add` is
    usually a member, so always pass `user.id`.

### Reaction events

`on_reaction_add` and `on_reaction_remove` receive the reaction and the user
(a `GuildMember` in a guild when known, otherwise a `User`), but only for
cached messages. The raw events fire for every message and carry a
[RawReactionActionEvent][fluxer.RawReactionActionEvent]:

```py
@bot.event
async def on_raw_reaction_add(payload: fluxer.RawReactionActionEvent):
    if payload.message_id == ROLE_MESSAGE_ID and str(payload.emoji) == "✅":
        guild = bot.get_guild(payload.guild_id)
        ...
```

`on_reaction_clear`, `on_reaction_clear_emoji` and their raw versions report
clears. See [Events](events.md#messages-and-reactions) for the full list.

## Stickers

### Getting and sending stickers

`guild.stickers` holds the cached [Sticker][fluxer.Sticker] objects, and
`guild.fetch_stickers()` fetches them with their uploader in `sticker.user`.
A sticker has a `name`, a `description`, `tags`, `animated` and `url`.

Send up to 3 stickers with a message by ID. `send()` and `reply()` take
`sticker_ids` as a keyword:

```py
sticker = guild.stickers[0]
await channel.send(sticker_ids=[sticker.id])
await message.reply("Ship it", sticker_ids=[sticker.id])
```

The stickers of a received message are in `message.stickers`. Using a sticker
from another guild needs `USE_EXTERNAL_STICKERS`.

### Creating and deleting stickers

Stickers are created the same way as emojis, in batches of up to 50. Each item
has a `name` and a base64 `image`, and optionally a `description` and `tags`:

```py
image = base64.b64encode(Path("shipit.png").read_bytes()).decode()
result = await guild.bulk_create_stickers([
    {"name": "shipit", "image": image, "description": "Ship it", "tags": ["deploy"]},
])

sticker = await guild.clone_sticker(source_sticker_id=1501314428688998183)

await sticker.delete(reason="Replaced")
```

`clone_sticker()` needs the source guild to have the `CLONE_STICKER_ENABLED`
feature, but you don't need to be in that guild. Like emojis, fluxer.py has no
`Sticker.edit()` yet.

## Things to know

- Creating emojis and stickers needs `CREATE_EXPRESSIONS`. You can delete your
  own uploads with it; deleting other people's needs `MANAGE_EXPRESSIONS`.
- Emoji names are 2 to 32 ASCII letters, digits and underscores; sticker names
  are 2 to 30 characters. A sticker description is 1 to 500 characters, and a
  sticker has at most 10 tags.
- Images can be at most 512 KiB by default. Fluxer accepts PNG, JPEG, WebP, GIF,
  APNG, AVIF (not animated) and SVG, among others.
- A guild can have 500 emojis and 500 stickers by default.
- A message can have up to 30 different reaction emojis by default.
- Adding an emoji nobody has reacted with yet needs `ADD_REACTIONS`, and a
  custom emoji also needs `USE_EXTERNAL_EMOJIS`.
- Rate limits: creating, cloning and deleting emojis or stickers allow 10
  requests per 30 seconds per guild, bulk creation 6 per minute, and reactions
  30 requests per 10 seconds per channel. Deleting also has a cap of 300 per
  day.
- Equivalents not available yet: `Guild.create_custom_emoji()`,
  `Guild.create_sticker()`, `Emoji.edit()`, `Sticker.edit()` and
  `Reaction.users()`. Fluxer has all of these routes; fluxer.py doesn't wrap
  them yet. Use `bulk_create_emojis()` and `bulk_create_stickers()` to create.
- Fluxer emojis can't be limited to roles, so `emoji.roles` is always empty.
  `emoji.managed` and `emoji.available` aren't Fluxer fields and keep their
  defaults.
