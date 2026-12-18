---
icon: lucide/circle-help
---

# FAQ

Short answers to common questions, with links to the pages that explain them.

## General

### Where are intents?

Fluxer has no gateway intents, so there is nothing to enable: every bot gets
every event. Remove `intents=` from your client. To stop receiving some events,
pass their names in `ignored_events=` (see
[Presence](../guide/presence.md#intents-and-event-filtering)). To keep fewer
members in memory, use `cache_members=False`. See
[Coming from discord.py](migrating.md#no-intents) and [Caching](../guide/caching.md).

### Are there slash commands, buttons or polls?

No. Fluxer has no interactions, application commands, message components or
polls, so fluxer.py builds commands from message prefixes. For paginated
embeds, use the `fluxer-ext-menus` package, which works with reactions. See
[Not available](migrating.md#not-available).

### How do I run the bot inside my own event loop, or next to a web server?

Use `await bot.start(token)` instead of `bot.run(token)`, for example inside
`asyncio.gather()`. See [Running your bot](../guide/running.md).

### How do I connect to a Fluxer instance other than fluxer.com?

Pass `instance_url="https://chat.example.org"` when you create the client. See
[Running your bot](../guide/running.md#other-fluxer-instances).

## Cache and events

### Why does `get_member()` return `None` for someone who is in the guild?

The member cache is usually incomplete: Fluxer sends only the members a bot
needs right away. Use `await guild.fetch_member(user_id)` when `get_member()`
returns `None`. See [Getting members](../guide/guilds-members.md#getting-members).

### Why does my `on_ready` code see no guilds?

`on_ready` fires as soon as Fluxer sends Ready, before the guilds arrive. Each
guild then fires `on_guild_available`; move guild setup there. See
[Coming from discord.py](migrating.md#on_ready-fires-earlier).

### Do I need `process_commands()` in my `on_message`?

No. A `Bot` runs commands on its own, even when you define `on_message`. Calling
`process_commands()` yourself runs every command twice. See
[How a message becomes a command](../ext/commands/index.md#how-a-message-becomes-a-command).

## Messages and channels

### How do I read more than 100 messages?

`history()` returns one page of at most 100. Fetch the next page from the
oldest message you got:

```py
messages = []
before = None
while len(messages) < 500:
    page = [m async for m in channel.history(limit=100, before=before)]
    if not page:
        break
    messages.extend(page)
    before = page[-1].id
```

See [Fetching and history](../guide/messages.md#fetching-and-history).

### How do I delete a message after a few seconds?

There is no `delete_after`. Sleep, then delete:

```py
message = await ctx.send("This disappears in 10 seconds")
await asyncio.sleep(10)
await message.delete()
```

### How do I tell a text channel from a voice channel?

Every channel is a `fluxer.Channel`. Check `channel.type` or a helper such as
`channel.is_text_channel` or `channel.is_voice_channel`. See
[Channels](../guide/channels.md).

### How do I send a DM?

`await user.send("Hi")` or `await member.send("Hi")`. See
[DMs](../guide/channels.md#dms).

## Errors

### What exactly was wrong with my request?

Catch [`HTTPException`][fluxer.HTTPException] (or `BadRequest`) and read
`error.errors`, which lists each rejected field with its path and reason.
Include `error.request_id` when you report a problem. See
[Exceptions](../guide/overview.md#exceptions).

### Where do command errors go?

To `on_command_error`, or to a command's or cog's own error handler. See
[Errors](../ext/commands/errors.md).
