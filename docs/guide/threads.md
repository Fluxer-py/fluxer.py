---
icon: lucide/messages-square
---

# Threads

A Fluxer thread is a channel, so fluxer.py models threads with the same
`Channel` class as every other channel. `fluxer.channel.Thread` is an alias of
`Channel`, the equivalent name. Use `channel.is_thread` to tell a
thread apart, and `thread.parent` to get the channel it lives in.

Thread events (`on_thread_create`, `on_thread_update`, ...) are listed on the
[Events](events.md#channels-and-threads) page.

## Starting a thread

Start a thread from a message, or start one on its own in a text or
announcement channel:

```py
# From a message: always a public thread whose ID is the message's ID
thread = await message.create_thread(name="Discussion")

# Without a message: private by default, like the equivalent
thread = await channel.create_thread(name="Staff only")
thread = await channel.create_thread(
    name="Open chat",
    type=fluxer.ChannelType.PUBLIC_THREAD,
    auto_archive_duration=1440,
)
```

`auto_archive_duration` is the number of minutes without activity before the
thread archives: `60`, `1440`, `4320` or `10080`. When you leave it out Fluxer
uses `4320` (3 days). Fluxer does not apply the channel's
`default_auto_archive_duration` to new threads, so fluxer.py doesn't send it
either, unlike the equivalent.

`message.thread` returns the thread started from a message, and
`message.fetch_thread()` fetches it.

## Editing, archiving and deleting

`Channel.edit()` sends only the fields you pass:

```py
await thread.edit(name="Resolved", archived=True, locked=True)
await thread.edit(slowmode_delay=10)
await thread.delete(reason="Spam")
```

The thread's owner and thread moderators can rename, archive, lock and change
`auto_archive_duration` or `invitable`. Any member can unarchive a thread, and
sending a message in an archived thread unarchives it too. Changing the
slowmode and unlocking need a thread moderator: the guild owner, an
administrator, or a member with `MANAGE_THREADS` on the parent channel.

The same `edit()` works on regular channels, for example
`await channel.edit(topic="Rules", default_thread_slowmode_delay=30)`.

## Members

```py
await thread.join()
await thread.leave()
await thread.add_user(member)
await thread.remove_user(member)

members = await thread.fetch_members()     # every ThreadMember
member = await thread.fetch_member(user_id)
```

`thread.me` is the bot's own `ThreadMember`, and `thread.thread_members` holds
the members seen joining since the thread was cached.

## Finding threads

Active threads are cached:

```py
guild.threads                 # every cached thread in the guild
guild.get_thread(thread_id)
channel.threads               # cached threads of one channel
channel.get_thread(thread_id)
```

Archived threads leave the cache. Fetch them page by page with
`archived_threads()`, newest first:

```py
async for thread in channel.archived_threads(limit=50):
    print(thread.name)

# Private archived threads need a thread moderator
async for thread in channel.archived_threads(private=True):
    ...

# Only the private threads the bot is in
async for thread in channel.archived_threads(private=True, joined=True):
    ...
```

`await guild.active_threads()` fetches every active thread in the guild without
adding them to the cache.

## Thread permissions

Threads have no permission overwrites of their own. `thread.permissions_for()`
returns the parent channel's permissions, and sending in a thread needs
`SEND_MESSAGES_IN_THREADS` instead of `SEND_MESSAGES`. The thread permissions
are `MANAGE_THREADS`, `CREATE_PUBLIC_THREADS`, `CREATE_PRIVATE_THREADS` and
`SEND_MESSAGES_IN_THREADS`.

## Commands

`commands.ThreadConverter` turns an ID, a `<#id>` mention or a name into a
cached thread, and raises `ThreadNotFound` otherwise. Since `Thread` is the same
class as `Channel`, a `fluxer.Channel` annotation still uses the channel
converter, so ask for the thread converter explicitly:

```py
@bot.command()
async def close(ctx, thread: commands.ThreadConverter):
    await thread.edit(archived=True, locked=True)
```

## Forum and media channels

A forum channel has posts instead of messages, and every post is a public
thread with a first message. A media channel is a forum that can hide media
download options. Both are `Channel` objects too (`fluxer.channel.ForumChannel`
is an alias): `channel.is_forum` is true for both, and `channel.is_media()` only
for a media channel.

Start a post with `create_post()`. It needs something to show in the first
message, and returns the post and that message:

```py
thread, message = await forum.create_post(
    name="Bot won't start",
    content="Here is my traceback",
    file=fluxer.File("traceback.txt"),
    applied_tags=[forum.get_tag(tag_id)],
)
```

The equivalent is `ForumChannel.create_thread()`. On fluxer.py's single
`Channel` class the two return different things, so `create_thread()` on a forum
raises `TypeError` and points you to `create_post()`.

### Tags

`forum.available_tags` lists the tags as `ForumTag` objects, and
`forum.get_tag(id)` finds one. A post keeps the IDs of its tags in
`thread.applied_tags`.

```py
tag = await forum.create_tag(name="Solved", emoji="✅")
await forum.edit_tag(tag, name="Resolved", emoji="✅")   # replaces the whole tag
await forum.delete_tag(tag)

# Or set the full list at once: missing tags are deleted
await forum.edit(available_tags=[*forum.available_tags, fluxer.ForumTag(name="Bug")])
```

A `moderated` tag can only be applied or removed by thread moderators.

### Forum settings

```py
await forum.edit(
    require_tag=True,                                  # posts need a tag
    default_reaction_emoji="👍",
    default_layout=fluxer.ForumLayoutType.gallery_view,  # forums only
    default_sort_order=fluxer.ForumOrderType.creation_date,
    default_tag_setting="match_all",                   # Fluxer only
    default_thread_slowmode_delay=10,
)
await media.edit(hide_media_download_options=True)    # media channels only
```

`forum.flags` is a `ChannelFlags` with `require_tag` and
`hide_media_download_options`. In a forum, `slowmode_delay` limits how often a
member can create a post.

### Posts

Posts are threads, so everything above works on them. They also take tags and
pinning:

```py
await thread.edit(applied_tags=[tag], pinned=True)
```

A forum has at most one pinned post, and archiving a post unpins it.
`thread.flags.pinned` tells you whether a post is pinned.

## Searching threads

Fluxer can search a channel's threads, archived ones included, by name and
tag. This has no equivalent:

```py
result = await forum.search_threads(name="crash", tags=[bug_tag], archived=False)
for thread in result.threads:
    print(thread.name)
print(result.total_results, result.has_more)   # page with offset=...
```

Forum posts come back with their first message in `result.first_messages`.
While Fluxer builds the guild's thread index, `result.indexing` is true and the
page is empty; retry after `result.retry_after` seconds.

`await forum.fetch_post_data([post, post_id])` returns the creator
(`owner`, a `GuildMember`) and the first message of up to 100 posts, keyed by
post ID.

## Webhooks

A webhook posts in a thread of its channel with `thread=`, and a webhook in a
forum or media channel creates a post with `thread_name=`:

```py
await webhook.send("Build passed", thread=thread)
await webhook.send("New report", thread_name="Crash on startup", applied_tags=[tag])

message = await webhook.send("Deploying...", thread=thread, wait=True)
await message.edit(content="Deployed")      # stays in the thread

await webhook.fetch_message(message_id, thread=thread)
await webhook.edit_message(message_id, content="...", thread=thread)
await webhook.delete_message(message_id, thread=thread)
```

A forum or media webhook needs either `thread` or `thread_name`. The GitHub and
Slack helpers take `thread=` as well.

## Things to know

- `fetch_members()`, `fetch_member()` and `guild.active_threads()` are bot-only.
  Fluxer returns 404 to user accounts.
- User accounts must declare Fluxer's `channel_threads` capability to use thread
  routes. fluxer.py sends it on every thread request; bots don't need it.
- Announcement channels (publishing and following) are on the
  [Messages](messages.md#announcement-channels) page.
