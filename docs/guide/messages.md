---
icon: lucide/forward
---

# Messages

Sending, editing and deleting messages, reading history, pins, search, replies,
forwards and announcement channels. Embeds and attachments are on the
[Embeds and files](embeds-files.md) page.

## Sending

[`Channel.send()`][fluxer.Channel.send] works in any channel you can send
messages in: text, voice and announcement channels, threads, DMs and group DMs.
It returns the [`Message`][fluxer.Message] that was sent:

```py
message = await channel.send("Hello!")

await channel.send(embed=fluxer.Embed(title="Status", description="All good"))
await channel.send("Report attached", file=fluxer.File("report.pdf"))
await channel.send("No pings", allowed_mentions=fluxer.AllowedMentions.none())
await channel.send(sticker_ids=[sticker.id])
```

Users and members have `send()` too, which opens a DM first. `create_dm()`
returns the DM channel itself:

```py
await member.send("Welcome to the server!")

dm = await user.create_dm()
await dm.send("Hi")
```

In a command, `ctx.send()` sends to the channel the command was used in.

## Editing and deleting

[`Message.edit()`][fluxer.Message.edit] changes only the fields you pass and
returns the edited message. The object you called it on isn't updated:

```py
message = await message.edit(content="Fixed a typo")
message = await message.edit(embed=new_embed)   # the text stays the same
message = await message.edit(content=None)      # clear the text
message = await message.edit(embeds=[])         # remove every embed
```

`attachments=` keeps only the attachments you list; see
[Embeds and files](embeds-files.md). You can change anything in your own
messages. With `MANAGE_MESSAGES` you can edit someone else's message only to
suppress its embeds or change the title and alt text of its attachments.

```py
await message.delete()
```

You can always delete your own messages. Deleting someone else's in a guild
needs `MANAGE_MESSAGES`.

When you only know a message's ID, `channel.get_partial_message(message_id)`
gives you a [`PartialMessage`][fluxer.PartialMessage] that can be edited,
deleted, replied to, reacted to and pinned without fetching it first:

```py
partial = channel.get_partial_message(message_id)
await partial.delete()
full = await partial.fetch()      # the full Message, if you need it
```

## Fetching and history

```py
message = await channel.fetch_message(message_id)

recent = await channel.fetch_messages(limit=20)          # newest first

async for message in channel.history(limit=100, before=message_id):
    print(message.author, message.content)
```

`history()` takes at most one of `before`, `after` and `around`, each a message
ID. To pass a time, turn it into an ID with
[`datetime_to_snowflake()`][fluxer.utils.datetime_to_snowflake] (see
[Utilities](utilities.md#snowflakes)). Fetching messages needs `READ_MESSAGE_HISTORY`
for anything older than the guild's history cutoff.

## Bulk deleting

[`Channel.purge()`][fluxer.Channel.purge] looks at the most recent messages and
deletes them in a single request. Pass `check` to delete only some of them:

```py
deleted = await channel.purge(limit=50)
deleted = await channel.purge(limit=100, check=lambda m: m.author.id == spammer.id)
await ctx.send(f"Deleted {len(deleted)} messages")
```

To delete messages you already have the IDs of, use
[`Channel.delete_messages()`][fluxer.Channel.delete_messages] with up to 100
IDs. Both work in guild channels only and need `MANAGE_MESSAGES`. Messages of
any age can be bulk-deleted.

## Pins

```py
await message.pin()
await message.unpin()

pins = await channel.fetch_pinned_messages()             # newest pin first
older = await channel.fetch_pinned_messages(limit=10, before="2026-01-01T00:00:00Z")
```

Pinning needs `PIN_MESSAGES` in a guild. Only `default` and `reply` messages can
be pinned, and Fluxer posts a system message (`MessageType.pins_add`) for each
pin. `fetch_pinned_messages()` returns up to 50 pins per call; `before` is the
pin time, as an ISO 8601 string.

## Typing indicator

```py
async with channel.typing():
    result = await slow_work()
await channel.send(result)

await channel.trigger_typing()   # show it once
```

## Searching messages

Fluxer indexes messages for search. Search one channel, one guild, or either
from the client:

```py
result = await channel.search_messages(content="release notes")
result = await guild.search_messages(content="bug", author_id=[user.id], has=["image"])
result = await bot.search_messages(context_guild_id=guild.id, pinned=True)
```

The result is a [`SearchResult`][fluxer.SearchResult], or a
[`SearchIndexing`][fluxer.SearchIndexing] while Fluxer is still building the
index. Check which one you got, and try again later when it's indexing:

```py
if isinstance(result, fluxer.SearchIndexing):
    await ctx.send("Search isn't ready yet, try again in a minute.")
else:
    for message in result.messages:
        print(message.jump_url, message.content)
    print(f"{result.total} matches")
```

Results come in pages of `hits_per_page` messages (1 to 25, default 25). Ask for
the next one with `page=2`, up to page 400. Useful filters include `content`,
`exact_phrases`, `author_id`, `author_type` (`"user"`, `"bot"`, `"webhook"`),
`mentions`, `has` (`"image"`, `"file"`, `"link"`, `"embed"`, ...), `pinned`,
`min_id`/`max_id`, and `sort_by="timestamp"` or `"relevance"` with
`sort_order="asc"` or `"desc"`. Every filter is listed on
[`Channel.search_messages()`][fluxer.Channel.search_messages].

A guild search only covers channels where you have `VIEW_CHANNEL` and
`READ_MESSAGE_HISTORY`. `Client.search_messages()` needs `context_guild_id` or
`context_channel_id`.

## Replying

`message.reply()` sends a reply in the same channel. To reply from somewhere
else, or to a message you only have the ID of, pass it as `reference=` to any
`send()`:

```py
await message.reply("Got it")

await channel.send("Got it", reference=message)
await channel.send("Got it", reference=channel.get_partial_message(message_id))
```

`mention_author=False` replies without pinging the author.

## Forwarding

`message.forward()` forwards a message to a channel, a user, a member or a
command context, like the equivalent:

```py
await message.forward(log_channel)
await message.forward(ctx.author)          # in the author's DMs
await channel.get_partial_message(message_id).forward(ctx)
```

A forward carries no text of its own. Fluxer copies the original into the new
message's `message_snapshots`, and the copy stays the same when the original is
edited or deleted:

```py
@bot.event
async def on_message(message: fluxer.Message):
    ref = message.reference
    if ref is not None and ref.type is fluxer.MessageReferenceType.forward:
        snapshot = message.message_snapshots[0]
        print("Forwarded:", snapshot.content, snapshot.created_at)
```

By default every attachment and embed is copied. Fluxer lets you pick up to 10
of each, which the equivalent can't do:

```py
await message.forward(
    log_channel,
    attachments=[message.attachments[0]],   # Attachment objects or IDs
    embed_indices=[0],
)
```

`message.to_reference(type=fluxer.MessageReferenceType.forward)` builds the
same reference for `send(reference=...)`.

## Announcement channels

An announcement channel (`ChannelType.GUILD_ANNOUNCEMENT`) is a text channel
that other channels can follow. `channel.is_announcement` (or the equivalent
name `channel.is_news()`) tells you whether a channel is one. Convert a text channel
with `edit()`, and back again, which removes every follow:

```py
await channel.edit(type=fluxer.ChannelType.GUILD_ANNOUNCEMENT)
await channel.edit(type=fluxer.ChannelType.GUILD_TEXT)
```

### Publishing

`message.publish()` copies a message into every channel that follows the
announcement channel:

```py
message = await announcements.send("v2.0 is out!")
await message.publish()
message.flags.crossposted   # True
```

Only a `default` message that isn't a reply, a forward or a copy can be
published, and only once. A channel can publish 10 messages in a row, then one
every 6 minutes. Edits and deletions of a published message reach every copy.

### Following

`follow()` follows an announcement channel into a guild text channel, in any
guild, and returns the follower webhook Fluxer created. Delete that webhook to
unfollow:

```py
webhook = await announcements.follow(destination=ctx.channel)
webhook.type             # WebhookType.channel_follower
webhook.source_channel   # the followed channel's ID and name

await webhook.delete()   # unfollow

stats = await announcements.follower_stats()   # Fluxer only
print(stats.channel_count, stats.guild_count)
```

Following needs `VIEW_CHANNEL` on the announcement channel, and
`VIEW_CHANNEL` and `MANAGE_WEBHOOKS` on the destination.

### Copies

A copy is posted by the follower webhook, with `message.flags.is_crossposted`
set and a `reference` to the published message. When the original is deleted
the copy turns into a placeholder with `flags.source_message_deleted`.
`await copy.fetch_crosspost_source()` returns the public profile of the guild
it came from, even if you aren't a member. The system message Fluxer posts
when a channel starts following has `message.type == MessageType.channel_follow_add`.

## Things to know

- `send()` has no `delete_after`, and `delete()` has no `delay`. Use
  `asyncio.sleep()` and then `delete()`, or `send()` and a
  [task](../ext/tasks.md), instead.
- `history()` makes a single request and doesn't page past `limit`, so `limit`
  is 1 to 100 and can't be `None`. `fetch_messages()` has the same limit.
- `async with channel.typing()` sends one typing request when it starts and
  doesn't refresh it, so the indicator can disappear during long work.
- Only `default`, `reply`, pin, join, channel-follow and thread-created
  messages can be deleted. Other system messages can't.
- `message.ack()` marks a channel as read for user accounts only; Fluxer
  rejects it for bots. `channel.ack_pins()` works for both.
- The author of a published announcement message can edit it 3 times in a row,
  then once every 20 minutes.
- A forward can't be edited. Fluxer answers `edit()` with a 400 error.
- Forwarding needs permission to read the original and to send in the
  destination.
- `to_reference()` and `forward()` have no `fail_if_not_exists` option, because
  Fluxer's message reference has no such field.
