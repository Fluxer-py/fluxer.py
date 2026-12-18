---
icon: lucide/circle-dot
---

# Presence

A presence is a user's status (online, idle, do not disturb, offline) plus an
optional custom status. This page covers setting the bot's own presence and
reading other users' presences. The classes are in the
[Activities and presence](../api/activities-presence.md) reference, and the
events are on the [Events](events.md#members-and-users) page. The
[Overview](overview.md#connections-and-presence) has a short version of this
page.

## Setting your presence

[`Client.change_presence()`][fluxer.Client.change_presence] sets the bot's
status and custom status:

```py
await bot.change_presence(status="idle", activity="Answering questions")
await bot.change_presence(status="dnd")                  # keeps the custom status
await bot.change_presence(activity=None)                 # clears it, back to online
```

`status` is one of `"online"` (the default), `"idle"`, `"dnd"`, `"invisible"`
or `"offline"`. A [`Status`][fluxer.Status] member such as
`fluxer.Status.idle` works too. Fluxer stores `"offline"` as `"invisible"`, and
both show you as offline with no custom status. Any other value raises
`ValueError`.

`status` is always sent, so a call without it sets you back to online. The
custom status works the other way: leave out `activity` to keep the current
one, or pass `None` to clear it.

`afk=True` marks the session as away. `since` is accepted for compatibility,
ignored by Fluxer, and emits a `DeprecationWarning`.

## Custom status

`activity` takes a string, a [`CustomActivity`][fluxer.CustomActivity] or a
mapping:

```py
await bot.change_presence(activity="Reading the docs")
await bot.change_presence(activity=fluxer.CustomActivity("Reading the docs"))
await bot.change_presence(
    activity={
        "text": "Back soon",
        "emoji_id": emoji.id,
        "expires_at": "2026-12-01T12:00:00Z",
    }
)
```

A `CustomActivity` publishes only its `name` as the text. The mapping accepts
`text`, `expires_at`, `emoji_id` and `emoji_name`, as in Fluxer's custom
status object; any other key raises `ValueError`. Fluxer limits `text` to 128
characters and wants `expires_at` in the future. `emoji_id` must be an
existing custom emoji, and Fluxer drops it when the account has no global
expressions entitlement. `emoji_name` is a single Unicode emoji and is ignored
when `emoji_id` is set.

Fluxer has no rich activities. [`Game`][fluxer.Game],
[`Streaming`][fluxer.Streaming], [`Spotify`][fluxer.Spotify] and
[`Activity`][fluxer.Activity] exist so ported code imports cleanly, but
passing one to `change_presence()` raises `ValueError`.

## Presence at login

fluxer.py sends no presence when it connects, so Fluxer starts the session
with the account's saved status. `Client` and `Bot` don't take `status=` or
`activity=` like the equivalents do. Set the presence once the session is ready:

```py
@bot.event
async def on_ready():
    await bot.change_presence(activity="Type !help")
```

`on_ready` fires again whenever a new session starts, so this also restores
the presence after a reconnect that couldn't resume. A resumed session keeps
its presence.

## Presence per shard

On an [`AutoShardedClient`][fluxer.AutoShardedClient] (or
`commands.AutoShardedBot`), each shard is its own Gateway session with its own
presence. [`change_presence()`][fluxer.AutoShardedClient.change_presence]
updates every connected shard by default, or one shard with `shard_id`:

```py
await bot.change_presence(activity="Serving every shard")
await bot.change_presence(status="idle", shard_id=0)
```

`on_ready` fires once, after every shard is ready, while `on_shard_ready`
fires each time one shard starts a session. To set the presence per shard:

```py
@bot.event
async def on_shard_ready(shard_id):
    await bot.change_presence(activity=f"Shard {shard_id}", shard_id=shard_id)
```

A `shard_id` that isn't connected raises `GatewayNotConnected`, and so does a
call when no shard is connected. See [Sharding](sharding.md#shard-information).

## Reading presences

Presences are cached on [`GuildMember`][fluxer.GuildMember]:

```py
member = guild.get_member(user_id)

member.status          # a Status, Status.offline until a presence arrives
member.raw_status      # the string Fluxer sent
member.custom_status   # a CustomStatus, or None
member.activity        # the custom status as a CustomActivity, or None
member.activities      # a tuple with at most that one CustomActivity
member.is_on_mobile()
member.is_afk()        # every one of the member's sessions is away
```

[`CustomStatus`][fluxer.CustomStatus] has `text`, `emoji_id`, `emoji_name`,
`emoji_animated` and `expires_at`. `activity` and `activities` let
ported checks keep working:

```py
if member.status is fluxer.Status.online and member.activity is not None:
    print(f"{member.display_name}: {member.activity.name}")
```

Fluxer reports a single combined status per user. There are no per-platform
statuses like the equivalent (`desktop_status`, `web_status`), only
`is_on_mobile()`. An invisible user shows as offline.

### Where cached presences come from

Fluxer sends presences only for users the session subscribes to, not for
every member of every guild. fluxer.py fills the cache from:

- `PRESENCE_UPDATE` events for cached members.
- `PRESENCE_UPDATE_BULK`, sent when an unavailable guild comes back.
- Member chunks from
  [`Client.request_guild_members(presences=True)`][fluxer.Client.request_guild_members].
  Fluxer leaves offline and invisible members out of these presences.
- Thread member lists that include presences.

```py
await bot.request_guild_members(guild.id, user_ids=[user_id], presences=True)
```

A member with no presence in the cache reads as `Status.offline`, so offline
is not proof that the user is really offline.

## Presence events

`on_presence_update` fires with the cached member before and after the change:

```py
@bot.event
async def on_presence_update(before, after):
    if before.status != after.status:
        print(f"{after} is now {after.status}")
    if before.custom_status != after.custom_status:
        print(f"{after} changed their custom status")
```

It fires only when the presence came through a guild and the member is
cached. [`on_raw_presence_update`](events.md#members-and-users) fires for every
`PRESENCE_UPDATE`, cached or not, with a
[`RawPresenceUpdateEvent`][fluxer.RawPresenceUpdateEvent]:

```py
@bot.event
async def on_raw_presence_update(payload):
    print(payload.user_id, payload.guild_id, payload.status, payload.custom_status)
```

It has `user_id`, `guild_id` and `guild` (both `None` for a presence that
came through no guild, such as a friend's), `status`, `raw_status`, `mobile`,
`afk`, `custom_status` and `raw_data`.

Presences from `PRESENCE_UPDATE_BULK` and member chunks update the cache
without firing either event.

## Intents and event filtering

fluxer.py accepts `intents=` on `Client` and `Bot` so ported code keeps
working, but Fluxer has no Gateway intents, so it filters nothing. Passing it
emits a `DeprecationWarning`; leave it out in new code.

```py
bot = commands.Bot(command_prefix="!")   # no intents needed
```

To receive fewer events, pass `ignored_events=` with the Gateway event names
Fluxer should stop sending. Fluxer drops them on the server, so no handler
runs and the cache doesn't see them:

```py
bot = commands.Bot(
    command_prefix="!",
    ignored_events=["TYPING_START", "MESSAGE_REACTION_ADD", "MESSAGE_REACTION_REMOVE"],
)
```

Names are the raw event names (`TYPING_START`, not `on_typing`),
case-insensitive, at most 256. `READY` and `RESUMED` can't be ignored. Ignoring
an event that updates the cache, such as `GUILD_MEMBER_UPDATE`, leaves that
part of the cache stale. Fluxer still sends `MESSAGE_CREATE` for a message
that mentions the bot directly or uses `@here`/`@everyone`, even when it is
ignored, so commands keep working when invoked with a mention prefix.

Fluxer also decides which events a session gets through subscriptions instead.
For presences, the session gets `PRESENCE_UPDATE` only for members it
subscribed to. fluxer.py doesn't expose that member subscription, so use
`request_guild_members(presences=True)` (above) to load presences on demand.

## Things to know

- Fluxer drops presence updates over 5 per connection in 20 seconds.
  fluxer.py waits instead of sending them, so a burst of `change_presence()`
  calls is delayed, not lost.
- Only a custom status can be published. There is no "Playing", "Streaming",
  "Listening to" or "Watching".
- A `CustomActivity` carries no emoji; pass a mapping with `emoji_name` or
  `emoji_id` for one.
- `change_presence()` raises `GatewayNotConnected` before the bot connects.
- Fluxer sends `PRESENCE_UPDATE` only for friends, group DM recipients and
  guild members the session lists in a Lazy Request. fluxer.py has no call
  that sends that member list, so `on_presence_update` rarely fires for a
  bot. Read presences from the cache after `request_guild_members()`.
- fluxer.py doesn't cache the `presences` list in Ready, or the presences in
  member list updates from
  [`request_lazy_members()`][fluxer.Client.request_lazy_members].
- `Intents` has no effect; use `ignored_events=` to filter events.
- The `ignored_events` list is sent when the session starts, so changing
  it means creating a new client.
