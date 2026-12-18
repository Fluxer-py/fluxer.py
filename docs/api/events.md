---
icon: lucide/radio
---

# Event reference

Every event fluxer.py dispatches, with its arguments. Register a handler with
[`Client.event`][fluxer.Client.event], [`Client.listen`][fluxer.Client.listen] or
`commands.Cog.listener()`, and wait for one with
[`Client.wait_for`][fluxer.Client.wait_for] (without the `on_` prefix). Handlers
are coroutines:

```py
@bot.event
async def on_message(message: fluxer.Message):
    ...
```

The [Events](../guide/events.md) guide explains how the cache affects these events,
with examples.

!!! info "Every dispatch also fires a raw event"
    Each gateway dispatch is also delivered as `on_<name>_data(payload)` with the
    unmodified payload dict, for example `on_message_create_data`. See
    [`on_<dispatch>_data`](#on_dispatch_data).

## Connection

### `on_connect()` { #on_connect }

The gateway socket opened. Fires again after every reconnect, so it can run many
times.

### `on_disconnect()` { #on_disconnect }

The gateway socket closed, for any reason. The client reconnects on its own.

### `on_ready()` { #on_ready }

The session is ready and `client.user` is set.

!!! warning "Fires before the guilds arrive"
    For a bot, every guild is still unavailable when `on_ready` fires. Each guild
    then arrives as [`on_guild_available`](#on_guild_available). The equivalent waits
    for that burst first, so code that reads guild data belongs in `on_guild_available`.

### `on_resumed()` { #on_resumed }

A dropped session resumed without missing events.

### `on_error(event_method, *args, **kwargs)` { #on_error }

An event handler raised. The exception is available through `sys.exc_info()`.
Without any `on_error` handler the error is logged; overriding
[`Client.on_error`][fluxer.Client.on_error] in a subclass replaces that default.

- `event_method` (`str`): The name of the event whose handler raised, such as `"on_message"`.
- `*args`, `**kwargs`: The arguments that event was dispatched with.

## Guilds

### `on_guild_join(guild)` { #on_guild_join }

The bot joined a guild.

- `guild` ([`Guild`][fluxer.Guild]): The guild that was joined.

### `on_guild_remove(guild)` { #on_guild_remove }

The bot left or was removed from a guild.

- `guild` ([`Guild`][fluxer.Guild]): The guild that was left.

### `on_guild_available(guild)` { #on_guild_available }

A guild became available. On connect, this fires once for every guild after
`on_ready`.

- `guild` ([`Guild`][fluxer.Guild]): The guild that became available.

### `on_guild_unavailable(guild)` { #on_guild_unavailable }

An available guild became unavailable, usually because of a Fluxer outage.

- `guild` ([`Guild`][fluxer.Guild]): The guild that became unavailable.

### `on_guild_update(before, after)` { #on_guild_update }

A guild's settings changed.

- `before` ([`Guild`][fluxer.Guild]): A snapshot from before the change.
- `after` ([`Guild`][fluxer.Guild]): The updated guild.

### `on_guild_emojis_update(guild, before, after)` { #on_guild_emojis_update }

A guild's custom emojis were added, edited or removed.

- `guild` ([`Guild`][fluxer.Guild]): The guild.
- `before` (`list[`[`Emoji`][fluxer.Emoji]`]`): The emojis before the change.
- `after` (`list[`[`Emoji`][fluxer.Emoji]`]`): The emojis after the change.

### `on_guild_stickers_update(guild, before, after)` { #on_guild_stickers_update }

A guild's stickers were added, edited or removed.

- `guild` ([`Guild`][fluxer.Guild]): The guild.
- `before` (`list[`[`Sticker`][fluxer.Sticker]`]`): The stickers before the change.
- `after` (`list[`[`Sticker`][fluxer.Sticker]`]`): The stickers after the change.

### `on_guild_role_create(role)` { #on_guild_role_create }

- `role` ([`Role`][fluxer.Role]): The role that was created.

### `on_guild_role_update(before, after)` { #on_guild_role_update }

A role changed. Also fires once per role when roles are reordered.

- `before` ([`Role`][fluxer.Role]): A snapshot from before the change.
- `after` ([`Role`][fluxer.Role]): The updated role.

### `on_guild_role_delete(role)` { #on_guild_role_delete }

- `role` ([`Role`][fluxer.Role]): The role that was deleted.

### `on_audit_log_entry_create(entry)` { #on_audit_log_entry_create }

A new entry was added to a guild's audit log. Needs the `VIEW_AUDIT_LOG` permission.

- `entry` ([`AuditLogEntry`][fluxer.AuditLogEntry]): The new entry.

### `on_invite_create(invite)` { #on_invite_create }

An invite was created. Needs `MANAGE_CHANNELS` on the channel.

- `invite` ([`Invite`][fluxer.Invite]): The new invite.

### `on_invite_delete(invite)` { #on_invite_delete }

An invite was deleted or expired.

- `invite` ([`Invite`][fluxer.Invite]): A partial invite with only `code`, `channel_id` and `guild_id` set.

### `on_webhooks_update(channel)` { #on_webhooks_update }

A channel's webhooks were created, edited or deleted. Fetch them to see what changed.

- `channel` ([`Channel`][fluxer.Channel]): The channel whose webhooks changed.

## Channels

### `on_guild_channel_create(channel)` { #on_guild_channel_create }

- `channel` ([`Channel`][fluxer.Channel]): The new guild channel.

### `on_guild_channel_update(before, after)` { #on_guild_channel_update }

A guild channel changed. Also fires once per channel when channels are reordered.

- `before` ([`Channel`][fluxer.Channel]): A snapshot from before the change.
- `after` ([`Channel`][fluxer.Channel]): The updated channel.

### `on_guild_channel_delete(channel)` { #on_guild_channel_delete }

- `channel` ([`Channel`][fluxer.Channel]): The deleted guild channel.

### `on_guild_channel_pins_update(channel, last_pin)` { #on_guild_channel_pins_update }

A message was pinned or unpinned in a guild channel.

- `channel` ([`Channel`][fluxer.Channel]): The channel.
- `last_pin` (`datetime | None`): When the most recent pin was made, or `None` if no pins remain.

### `on_private_channel_update(before, after)` { #on_private_channel_update }

A group DM changed (name, icon, owner).

- `before` ([`Channel`][fluxer.Channel]): A snapshot from before the change.
- `after` ([`Channel`][fluxer.Channel]): The updated group DM.

### `on_private_channel_pins_update(channel, last_pin)` { #on_private_channel_pins_update }

A message was pinned or unpinned in a DM or group DM.

- `channel` ([`Channel`][fluxer.Channel]): The channel.
- `last_pin` (`datetime | None`): When the most recent pin was made, or `None`.

## Threads

Threads are [`Channel`][fluxer.Channel] objects with `is_thread` set. See also the
[Threads and forums](threads-forums.md) reference.

### `on_thread_create(thread)` { #on_thread_create }

A new thread was created.

- `thread` ([`Channel`][fluxer.Channel]): The new thread.

### `on_thread_join(thread)` { #on_thread_join }

The bot joined, or gained access to, an existing thread.

- `thread` ([`Channel`][fluxer.Channel]): The thread.

### `on_thread_update(before, after)` { #on_thread_update }

A cached thread changed. Archived threads leave the cache after this event.

- `before` ([`Channel`][fluxer.Channel]): A snapshot from before the change.
- `after` ([`Channel`][fluxer.Channel]): The updated thread.

### `on_thread_delete(thread)` { #on_thread_delete }

A cached thread was deleted. Also fires for each thread of a deleted channel.

- `thread` ([`Channel`][fluxer.Channel]): The deleted thread.

### `on_thread_remove(thread)` { #on_thread_remove }

The bot left, or lost access to, a thread.

- `thread` ([`Channel`][fluxer.Channel]): The thread.

### `on_thread_member_join(member)` { #on_thread_member_join }

- `member` ([`ThreadMember`][fluxer.ThreadMember]): The member who joined.

### `on_thread_member_remove(member)` { #on_thread_member_remove }

Fires only for members seen joining since the thread was cached. Use
[`on_raw_thread_member_remove`](#on_raw_thread_member_remove) for every removal.

- `member` ([`ThreadMember`][fluxer.ThreadMember]): The member who left.

### `on_raw_thread_update(payload)` { #on_raw_thread_update }

A thread changed, cached or not.

- `payload` ([`RawThreadUpdateEvent`][fluxer.RawThreadUpdateEvent]): The event data.

### `on_raw_thread_delete(payload)` { #on_raw_thread_delete }

A thread was deleted, cached or not.

- `payload` ([`RawThreadDeleteEvent`][fluxer.RawThreadDeleteEvent]): The event data.

### `on_raw_thread_member_remove(payload)` { #on_raw_thread_member_remove }

A member left a thread, cached or not.

- `payload` ([`RawThreadMembersUpdate`][fluxer.RawThreadMembersUpdate]): The event data.

!!! note
    User accounts receive thread events only when they identify with Fluxer's
    `CHANNEL_THREADS` session flag, which fluxer.py does not send yet. Bots always
    receive them.

## Members and users

### `on_member_join(member)` { #on_member_join }

- `member` ([`GuildMember`][fluxer.GuildMember]): The member who joined.

### `on_member_remove(member)` { #on_member_remove }

A member left, was kicked or was banned. Fires only when the member was cached.

- `member` ([`GuildMember`][fluxer.GuildMember]): The member who left.

### `on_raw_member_remove(payload)` { #on_raw_member_remove }

A member left, cached or not.

- `payload` ([`RawMemberRemoveEvent`][fluxer.RawMemberRemoveEvent]): The event data.
  `payload.user` is the cached member, or else a [`User`][fluxer.User] that may hold only `id`.

### `on_member_update(before, after)` { #on_member_update }

A cached member's nickname, roles, timeout, guild avatar or other guild fields
changed. Needs the member cache (`cache_members=True`, the default).

- `before` ([`GuildMember`][fluxer.GuildMember]): A snapshot from before the change.
- `after` ([`GuildMember`][fluxer.GuildMember]): The updated member.

### `on_user_update(before, after)` { #on_user_update }

A user's name, avatar or other account fields changed. Also fires for the bot's own account.

- `before` ([`User`][fluxer.User]): A snapshot from before the change.
- `after` ([`User`][fluxer.User]): The updated user.

### `on_member_ban(guild, user)` { #on_member_ban }

- `guild` ([`Guild`][fluxer.Guild]): The guild the user was banned from.
- `user` ([`GuildMember`][fluxer.GuildMember] `|` [`User`][fluxer.User]): The cached member, or
  else a user that may hold only `id`.

### `on_member_unban(guild, user)` { #on_member_unban }

- `guild` ([`Guild`][fluxer.Guild]): The guild the user was unbanned from.
- `user` ([`User`][fluxer.User]): The unbanned user.

### `on_presence_update(before, after)` { #on_presence_update }

A cached member's status or custom status changed. Bots receive presences only
for members they subscribed to through a lazy member request. Presences that
arrive in bulk when a guild recovers update the cache without firing this event.

- `before` ([`GuildMember`][fluxer.GuildMember]): A snapshot from before the change.
- `after` ([`GuildMember`][fluxer.GuildMember]): The updated member.

### `on_raw_presence_update(payload)` { #on_raw_presence_update }

Any presence update, cached or not.

- `payload` ([`RawPresenceUpdateEvent`][fluxer.RawPresenceUpdateEvent]): The event data.

## Messages

### `on_message(message)` { #on_message }

A message was sent in a channel the bot can see. This includes the bot's own messages.

- `message` ([`Message`][fluxer.Message]): The new message.

### `on_message_edit(before, after)` { #on_message_edit }

A cached message was edited. Messages outside the message cache (the last
`max_messages` messages) don't fire this; use
[`on_raw_message_edit`](#on_raw_message_edit).

- `before` ([`Message`][fluxer.Message]): A snapshot from before the edit.
- `after` ([`Message`][fluxer.Message]): The edited message.

### `on_message_delete(message)` { #on_message_delete }

A cached message was deleted.

- `message` ([`Message`][fluxer.Message]): The deleted message.

### `on_bulk_message_delete(messages)` { #on_bulk_message_delete }

Messages were bulk deleted.

- `messages` (`list[`[`Message`][fluxer.Message]`]`): The cached messages among those deleted.

### `on_raw_message_edit(payload)` { #on_raw_message_edit }

A message was edited, cached or not.

- `payload` ([`RawMessageUpdateEvent`][fluxer.RawMessageUpdateEvent]): The event data,
  with `message` and `cached_message`.

### `on_raw_message_delete(payload)` { #on_raw_message_delete }

A message was deleted, cached or not.

- `payload` ([`RawMessageDeleteEvent`][fluxer.RawMessageDeleteEvent]): The event data,
  with `cached_message`.

### `on_raw_bulk_message_delete(payload)` { #on_raw_bulk_message_delete }

Messages were bulk deleted, cached or not.

- `payload` ([`RawBulkMessageDeleteEvent`][fluxer.RawBulkMessageDeleteEvent]): The event data,
  with `cached_messages`.

### `on_typing(channel, user, when)` { #on_typing }

Someone started typing.

- `channel` ([`Channel`][fluxer.Channel]): Where they are typing.
- `user` ([`GuildMember`][fluxer.GuildMember] `|` [`User`][fluxer.User]): Who is typing.
- `when` (`datetime`): When they started, in UTC.

### `on_raw_typing(payload)` { #on_raw_typing }

Someone started typing, whether or not the channel and user are cached.

- `payload` ([`RawTypingEvent`][fluxer.RawTypingEvent]): The event data.

## Reactions

### `on_reaction_add(reaction, user)` { #on_reaction_add }

A reaction was added to a cached message.

- `reaction` ([`Reaction`][fluxer.Reaction]): The reaction, with its updated count.
- `user` ([`GuildMember`][fluxer.GuildMember] `|` [`User`][fluxer.User]): Who reacted.

### `on_reaction_remove(reaction, user)` { #on_reaction_remove }

A reaction was removed from a cached message.

- `reaction` ([`Reaction`][fluxer.Reaction]): The reaction, with its updated count.
- `user` ([`GuildMember`][fluxer.GuildMember] `|` [`User`][fluxer.User]): Whose reaction was removed.

### `on_reaction_clear(message, reactions)` { #on_reaction_clear }

All reactions were removed from a cached message.

- `message` ([`Message`][fluxer.Message]): The message.
- `reactions` (`list[`[`Reaction`][fluxer.Reaction]`]`): The reactions that were removed.

### `on_reaction_clear_emoji(reaction)` { #on_reaction_clear_emoji }

Every reaction with one emoji was removed from a cached message.

- `reaction` ([`Reaction`][fluxer.Reaction]): The reaction that was cleared.

### `on_raw_reaction_add(payload)` { #on_raw_reaction_add }

- `payload` ([`RawReactionActionEvent`][fluxer.RawReactionActionEvent]): The event data, cached or not.

### `on_raw_reaction_remove(payload)` { #on_raw_reaction_remove }

- `payload` ([`RawReactionActionEvent`][fluxer.RawReactionActionEvent]): The event data, cached or not.

### `on_raw_reaction_clear(payload)` { #on_raw_reaction_clear }

- `payload` ([`RawReactionClearEvent`][fluxer.RawReactionClearEvent]): The event data, cached or not.

### `on_raw_reaction_clear_emoji(payload)` { #on_raw_reaction_clear_emoji }

- `payload` ([`RawReactionClearEmojiEvent`][fluxer.RawReactionClearEmojiEvent]): The event data, cached or not.

## Voice

### `on_voice_state_update(member, before, after)` { #on_voice_state_update }

A member joined, left, moved or changed state (mute, deafen, stream) in a guild
voice channel. Fluxer lets one user hold several voice connections; each has its
own `connection_id` and fires its own event. Voice states in DM and group calls
have no guild and fire no event; use `on_voice_state_update_data` for them.

- `member` ([`GuildMember`][fluxer.GuildMember]): The member.
- `before` ([`VoiceState`][fluxer.VoiceState]): The previous state. `before.channel_id` is `None` on a join.
- `after` ([`VoiceState`][fluxer.VoiceState]): The new state. `after.channel_id` is `None` on a leave.

### `on_voice_state_ack(payload)` { #on_voice_state_ack }

Fluxer acknowledged a voice state change sent by this client. Fluxer only.

- `payload` (`dict`): The raw acknowledgement, with `mutation_id` and, on failure, `error_code`.

## Commands

These come from [`fluxer.ext.commands`](ext/commands/bot.md).

### `on_command(ctx)` { #on_command }

A command was found and is about to run.

- `ctx` ([`Context`][fluxer.ext.commands.Context]): The invocation context.

### `on_command_completion(ctx)` { #on_command_completion }

A command finished without raising.

- `ctx` ([`Context`][fluxer.ext.commands.Context]): The invocation context.

### `on_command_error(ctx, error)` { #on_command_error }

A command raised, or failed a check, conversion or cooldown. Runs after the
command's own error handler and the cog's `cog_command_error`. With no handler
anywhere, the error is logged.

- `ctx` ([`Context`][fluxer.ext.commands.Context]): The invocation context.
- `error` ([`CommandError`][fluxer.ext.commands.CommandError]): The error. Exceptions from the
  command body arrive wrapped in [`CommandInvokeError`][fluxer.ext.commands.CommandInvokeError].
  See [Command errors](ext/commands/errors.md).

## Shards

These fire only on [`AutoShardedClient`][fluxer.AutoShardedClient] and
`commands.AutoShardedBot`. See [Sharding](../guide/sharding.md).

### `on_shard_connect(shard_id)` { #on_shard_connect }

- `shard_id` (`int`): The shard whose socket opened.

### `on_shard_disconnect(shard_id)` { #on_shard_disconnect }

- `shard_id` (`int`): The shard whose socket closed.

### `on_shard_ready(shard_id)` { #on_shard_ready }

- `shard_id` (`int`): The shard that became ready.

### `on_shard_resumed(shard_id)` { #on_shard_resumed }

- `shard_id` (`int`): The shard that resumed.

## Debug events

These need `enable_debug_events=True` on the client or bot.

### `on_socket_event_type(event_type)` { #on_socket_event_type }

- `event_type` (`str`): The dispatch name, such as `"MESSAGE_CREATE"`.

### `on_socket_raw_receive(msg)` { #on_socket_raw_receive }

- `msg` (`str`): Each received gateway frame.

### `on_socket_raw_send(payload)` { #on_socket_raw_send }

- `payload` (`str`): Each sent gateway frame.

## Fluxer events

### `on_fluxer_event(event)` { #on_fluxer_event }

A Fluxer dispatch that has no equivalent, or is only partly modelled,
as a typed object.

- `event` ([`RawFluxerEvent`][fluxer.events.RawFluxerEvent]): The event, with `name` (the
  dispatch name) and `data` (the payload). Some dispatches use a subclass such as
  [`RelationshipEvent`][fluxer.events.RelationshipEvent]; see
  [Raw event payloads](raw-events.md#fluxer-only-events).

### `on_<dispatch>(payload)` { #fluxer-dispatch-events }

Dispatches that fluxer.py doesn't model keep their Fluxer name, lowercased, and
pass the payload dict. For example `on_relationship_add`, `on_saved_message_create`,
`on_call_create`, `on_channel_pins_update`, `on_typing_start`,
`on_guild_members_chunk` and `on_channel_recipient_add`. The dispatch names are
listed in Fluxer's gateway events documentation.

- `payload` (`dict`): The unmodified payload.

### Compatibility names

These older fluxer.py names keep firing next to the events with the equivalent
names:

| Event | Arguments | Same dispatch as |
| --- | --- | --- |
| `on_channel_create` | `channel` | [`on_guild_channel_create`](#on_guild_channel_create) |
| `on_channel_update` | `channel` | [`on_guild_channel_update`](#on_guild_channel_update) |
| `on_channel_delete` | `channel` | [`on_guild_channel_delete`](#on_guild_channel_delete) |
| `on_guild_member_update` | `payload` (dict) | [`on_member_update`](#on_member_update) |
| `on_message_delete_bulk` | `payload` (dict) | [`on_bulk_message_delete`](#on_bulk_message_delete) |

## Raw payload events

### `on_<dispatch>_data(payload)` { #on_dispatch_data }

Every gateway dispatch, modelled or not, also fires `on_<dispatch>_data` with the
unmodified payload, for example `on_message_reaction_add_data` or
`on_voice_state_update_data`. Use these when you need a field the models don't cover.

- `payload` (`dict`): The unmodified payload.

## Not available

!!! info "Coming from discord.py"
    Fluxer has no feature behind these discord.py events, so they never fire:
    application commands and interactions, AutoMod, scheduled events, stage
    instances, soundboard sounds, polls, entitlements and subscriptions,
    integrations, and voice channel effects.
