---
icon: lucide/hash
---

# Channels

Every Fluxer channel, from a DM to a forum, is a `fluxer.Channel`. The
equivalent names (`TextChannel`, `VoiceChannel`, `CategoryChannel`,
`ForumChannel`, `Thread`, ...) are aliases of it in `fluxer.channel`, so check
`channel.type` or the helpers below to tell them apart.

| Type | `ChannelType` | Helper |
| --- | --- | --- |
| Text | `GUILD_TEXT` | `channel.is_text_channel` |
| Voice | `GUILD_VOICE` | `channel.is_voice_channel` |
| Category | `GUILD_CATEGORY` | `channel.is_category` |
| Announcement | `GUILD_ANNOUNCEMENT` | `channel.is_announcement`, `channel.is_news()` |
| Forum | `GUILD_FORUM` | `channel.is_forum` |
| Media | `GUILD_MEDIA` | `channel.is_forum`, `channel.is_media()` |
| Link | `GUILD_LINK` | `channel.url` holds the destination |
| Threads | `PUBLIC_THREAD`, `PRIVATE_THREAD`, `ANNOUNCEMENT_THREAD` | `channel.is_thread` |
| DM, group DM | `DM`, `GROUP_DM` | `channel.is_dm` |

Threads and forums are on the [Threads](threads.md) page, and announcement
channels on the [Messages](messages.md#announcement-channels) page.

## Getting channels

Guild channels are cached from the gateway:

```py
channel = bot.get_channel(channel_id)     # any cached channel or thread
channel = guild.get_channel(channel_id)   # a channel in this guild
guild.channels                            # every cached channel you can view, without threads

text = [c for c in guild.channels if c.is_text_channel]
```

`await bot.fetch_channel(channel_id)` asks the API instead, for a channel that
isn't cached. The result is a snapshot and isn't added to the cache.

## Creating channels

```py
category = await guild.create_category("Community")

general = await guild.create_text_channel("general", category=category, topic="Say hi")
news = await guild.create_text_channel("news", news=True)   # announcement channel
lounge = await guild.create_voice_channel("Lounge", category=category, user_limit=10)

help = await guild.create_forum("help", available_tags=[fluxer.ForumTag(name="Solved")])
gallery = await guild.create_forum("art", media=True)       # media channel

docs = await guild.create_link_channel("docs", url="https://py.fluxer.how")   # Fluxer only
```

All of them take `overwrites`, a mapping of roles or members to
`PermissionOverwrite`, and `reason` for the audit log:

```py
everyone = guild.default_role   # @everyone, whose ID is the guild ID
staff = await guild.create_text_channel(
    "staff",
    overwrites={
        everyone: fluxer.PermissionOverwrite(view_channel=False),
        moderators: fluxer.PermissionOverwrite(view_channel=True),
    },
)
```

Without `overwrites`, a channel in a category copies the category's overwrites.

## Editing channels

[`Channel.edit()`][fluxer.Channel.edit] sends only the arguments you pass and
returns the updated channel. The object you called it on isn't updated:

```py
channel = await channel.edit(name="announcements", topic="News and updates")
channel = await channel.edit(slowmode_delay=30)     # seconds, 0 to 21600
channel = await channel.edit(nsfw=True, reason="Age-restricted content")
channel = await channel.edit(topic=None)            # clear the topic
```

Editing a guild channel needs `MANAGE_CHANNELS`. Thread options (`archived`,
`locked`, ...) and forum options (`available_tags`, `require_tag`, ...) are on
the [Threads](threads.md) page. To change who can see or use a channel, use
`channel.set_permissions()`, described on the
[Permissions](permissions.md#channel-overwrites) page.

## Deleting channels

```py
await channel.delete(reason="No longer needed")
```

Deleting a guild channel needs `MANAGE_CHANNELS`. On a DM, `delete()` closes the
DM; on a group DM, it leaves the group.

## DMs

`user.create_dm()` (or `member.create_dm()`) opens a DM channel with a user, or
returns the one that is already open. `user.send()` does that for you:

```py
dm = await user.create_dm()
await dm.send("Hi!")

await member.send("Welcome!")   # same thing
```

DM and group DM channels have `channel.is_dm` set, `channel.guild` is `None`,
and `channel.recipients` lists the other users. In a command,
`commands.dm_only()` and `commands.guild_only()` limit where it can run.

## Things to know

- There is no `position` argument: Fluxer places a new channel itself (last, or
  after the text channels in a category).
- Fluxer lowercases text, announcement, forum and media channel names and turns
  spaces into hyphens, unless the guild has flexible channel names.
- `nsfw=False` (the default) inherits the age restriction from the category and
  the guild; `nsfw=True` turns it on for the channel.
- Only text and announcement channels can change type afterwards, with
  `channel.edit(type=...)`.
- `edit()` has no `position`, `category` or `overwrites` argument, so fluxer.py
  can't move a channel or change its category yet. Use `set_permissions()` for
  overwrites.
