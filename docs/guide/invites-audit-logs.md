---
icon: lucide/ticket
---

# Invites and audit logs

This page covers creating, listing and deleting invites, reading a guild's
audit log, and how the `reason` you pass to moderation methods ends up in it.
The models are in the API reference under [Invites](../api/invites.md) and
[Audit logs](../api/audit-logs.md), and the related events are on the
[Events](events.md#guilds) page.

## Creating invites

Create an invite from the channel it should open. The options are keyword
arguments, sent to Fluxer as given:

```py
invite = await channel.create_invite()   # never expires, unlimited uses

invite = await channel.create_invite(
    max_age=3600,     # seconds, 0 to 604800 (7 days); 0 never expires
    max_uses=10,      # 0 to 100; 0 is unlimited
    temporary=True,   # members who join this way are temporary
    unique=True,      # always make a new invite
)

await ctx.send(f"Join here: {invite}")   # str(invite) is invite.url
```

Without `unique=True`, Fluxer returns your existing invite to the same channel
with the same `max_age`, `max_uses` and `temporary`, if there is one. You need
`CREATE_INSTANT_INVITE` (alias `CREATE_INVITE`) on the channel. Threads, forum
channels and media channels can't have invites.

The returned [Invite][fluxer.Invite] carries the metadata Fluxer sends on
creation: `code`, `uses`, `max_uses`, `max_age`, `temporary`, `created_at` and
`expires_at` (both ISO 8601 strings; use
[parse_time][fluxer.utils.parse_time] for a `datetime`), plus the partial
`guild`, `channel` and `inviter`.

## Listing invites

```py
invites = await guild.invites()      # every invite in the guild, needs MANAGE_GUILD
invites = await channel.invites()    # one channel, needs MANAGE_CHANNELS

for invite in invites:
    print(invite.code, invite.inviter, f"{invite.uses}/{invite.max_uses or '∞'}")
```

Both return the full list, newest first, in one request: Fluxer doesn't
paginate invites. The guild's custom invite URL is never in these lists. Read
and change it with [Guild.get_vanity_url][fluxer.Guild.get_vanity_url] and
[Guild.update_vanity_url][fluxer.Guild.update_vanity_url].

## Fetching an invite by code

[Client.fetch_invite][fluxer.Client.fetch_invite] fetches an invite by its
code or its link, without using it up. It works for any invite, not only ones
in guilds the bot is in:

```py
invite = await bot.fetch_invite("aBc123")
invite = await bot.fetch_invite("https://fluxer.gg/aBc123")   # the code is taken from the link
print(invite.guild.name if invite.guild else None, invite.channel_id)
```

It raises `NotFound` when the invite doesn't exist, expired, or points to a
guild or channel that is gone. Codes of created invites are case-sensitive;
custom invite URL codes aren't.

In a command, annotate a parameter as `fluxer.Invite` to get the same lookup.
A code that doesn't resolve raises
[BadInviteArgument][fluxer.ext.commands.BadInviteArgument]:

```py
@bot.command()
async def inviteinfo(ctx: commands.Context, invite: fluxer.Invite):
    await ctx.send(f"{invite.code} leads to channel {invite.channel_id}")
```

## Deleting invites

```py
await invite.delete()
```

The invite's creator can delete it; anyone else needs `MANAGE_GUILD`.
Deleting the guild's custom invite URL raises
[NotFound][fluxer.NotFound]. To delete an invite you only have the code for,
find it in `guild.invites()` first.

## Invite events

```py
@bot.event
async def on_invite_create(invite):
    print(f"{invite.inviter} created {invite.code} in channel {invite.channel_id}")

@bot.event
async def on_invite_delete(invite):
    print(f"Invite {invite.code} was deleted or expired")
```

[on_invite_create](../api/events.md#on_invite_create) receives the full invite
with its metadata. [on_invite_delete](../api/events.md#on_invite_delete)
receives a partial `Invite` with only `code`, `channel_id` and `guild_id` set.
For guild invites, the bot gets both events only in channels where it has
`MANAGE_CHANNELS`. Fluxer doesn't send `on_invite_create` when `create_invite()`
returns an existing invite.

## Reading the audit log

[Guild.audit_logs][fluxer.Guild.audit_logs] fetches one page of the log,
newest first, as an [AuditLog][fluxer.audit_logs.AuditLog]. You need
`VIEW_AUDIT_LOG`.

```py
log = await guild.audit_logs(limit=20)

users = {user.id: user for user in log.users}
for entry in log.entries:
    who = users.get(entry.user_id)
    print(entry.action_type, who, entry.target_id, entry.reason)
```

The filters are keyword arguments, passed to Fluxer as given, so pass IDs
rather than objects:

| Argument | Meaning |
| --- | --- |
| `limit` | Entries per page, 0 to 100 (default 50). |
| `before` | Only entries older than this entry ID. |
| `after` | Only entries newer than this entry ID. Can't be combined with `before`. |
| `user_id` | Only entries made by this user. |
| `action_type` | Only entries with this action number (table below). |

```py
bans = await guild.audit_logs(action_type=22, limit=10)          # MEMBER_BAN_ADD
by_mod = await guild.audit_logs(user_id=moderator.id)
```

### Paging through the log

There is no async iterator yet, so page with `before` yourself:

```py
async def walk_audit_log(guild, **filters):
    before = None
    while True:
        params = dict(filters, limit=100)
        if before is not None:
            params["before"] = before
        page = await guild.audit_logs(**params)
        for entry in page.entries:
            yield entry
        if len(page.entries) < 100:
            return
        before = page.entries[-1].id

async for entry in walk_audit_log(guild, action_type=20):   # MEMBER_KICK
    ...
```

Fluxer keeps entries for 45 days.

## Entries and actions

Each [AuditLogEntry][fluxer.AuditLogEntry] has:

- `action_type`: the action as a plain integer.
- `user_id`: who did it; `0` when Fluxer itself made the change.
- `target_id`: the affected entity's ID as a string, the invite code for invite
  actions, or `None` for a bulk message delete.
- `reason`: the audit log reason, or `None`.
- `changes`: a list of [AuditLogChange][fluxer.audit_logs.AuditLogChange], each
  with `key`, `old_value` and `new_value`. A creation has only `new_value` and a
  deletion only `old_value`; `has_old_value` and `has_new_value` tell an absent
  side from an explicit `null`.
- `options`: an [AuditLogOptions][fluxer.audit_logs.AuditLogOptions] with the
  action's extra details (`channel_id`, `count`, `role_name`,
  `delete_message_seconds`, ...), or `None`.

Change values are passed through as Fluxer sends them: snowflakes and
permission masks are decimal strings, not ints.

```py
for entry in log.entries:
    for change in entry.changes:
        print(f"{change.key}: {change.old_value!r} -> {change.new_value!r}")
```

There is no action enum yet, so compare `action_type` with these numbers:

| Area | Actions |
| --- | --- |
| Guild | `1` GUILD_UPDATE (settings, custom invite URL, ownership) |
| Channels | `10` CREATE, `11` UPDATE, `12` DELETE; overwrites `13` CREATE, `14` UPDATE, `15` DELETE |
| Members | `20` KICK, `21` PRUNE, `22` BAN_ADD, `23` BAN_REMOVE, `24` UPDATE, `25` ROLE_UPDATE, `26` MOVE, `27` DISCONNECT, `28` BOT_ADD |
| Roles | `30` CREATE, `31` UPDATE, `32` DELETE |
| Invites | `40` CREATE, `41` UPDATE, `42` DELETE |
| Webhooks | `50` CREATE, `51` UPDATE, `52` DELETE |
| Emojis | `60` CREATE, `61` UPDATE, `62` DELETE |
| Messages | `72` DELETE, `73` BULK_DELETE, `74` PIN, `75` UNPIN |
| Stickers | `90` CREATE, `91` UPDATE, `92` DELETE |
| Threads | `110` CREATE, `111` UPDATE, `112` DELETE |

`21` and `41` are never recorded, but the filter accepts them. Two or more
single message deletions in a row by the same user in the same channel are
merged into one `73` entry with a new ID and a `count` option.

### Live entries

```py
@bot.event
async def on_audit_log_entry_create(entry):
    if entry.action_type == 22:
        print(f"User {entry.target_id} banned in {entry.guild_id}: {entry.reason}")
```

[on_audit_log_entry_create](../api/events.md#on_audit_log_entry_create) needs
`VIEW_AUDIT_LOG`. Entries from the event have `guild_id` set; entries from
`audit_logs()` don't. The event carries no `users` list, so resolve
`entry.user_id` through the cache, for example with
[Guild.get_member][fluxer.Guild.get_member].

## Reasons

Methods that change a guild take a keyword-only `reason`, which fluxer.py sends
as the `X-Audit-Log-Reason` header. It shows up as `entry.reason`:

```py
await member.kick(reason="Spamming invites")
await member.ban(delete_message_seconds=3600, reason="Raid account")
await guild.unban(user_id, reason="Appeal accepted")
await member.timeout(until="2026-12-01T00:00:00Z", reason="Cool down")
await member.edit(nick=None, reason="Inappropriate nickname")
await channel.edit(slowmode_delay=10, reason="Slow down")
await role.delete(reason="Unused")
```

Fluxer drops a blank reason, or one over 512 characters, and the request still
succeeds. A ban also stores its reason on the ban itself.

## Things to know

- These don't take `reason` yet, though Fluxer records an audit entry for them:
  [Invite.delete][fluxer.Invite.delete],
  [Channel.create_invite][fluxer.Channel.create_invite],
  [Guild.create_role][fluxer.Guild.create_role],
  [Channel.set_permissions][fluxer.Channel.set_permissions],
  [Channel.delete_messages][fluxer.Channel.delete_messages],
  [Message.delete][fluxer.Message.delete] and `pin()`/`unpin()`. Don't pass
  `reason=` to `create_invite()`: its keyword arguments go into the JSON body.
- fluxer.py sends the reason without percent-encoding it, and Fluxer
  percent-decodes the header. A `%` followed by two hex digits in your text
  will be decoded; write `%25` for a literal `%`.
- Equivalents not available yet: deleting an invite by code from the
  client, an audit log
  async iterator, an action enum, and the resolved `entry.user`,
  `entry.target`, `entry.before`/`entry.after` and `entry.created_at`. Use
  `user_id`, `target_id`, `changes` and
  [snowflake_to_datetime][fluxer.utils.snowflake_to_datetime]`(entry.id)`
  instead.
- `audit_logs()` filters take IDs and numbers, not `user=`, `action=` or
  `datetime` bounds like the equivalent, and there's no `oldest_first`.
- Invite fields `created_at` and `expires_at` are strings, and the metadata
  fields (`uses`, `max_uses`, `max_age`, `created_at`) are `None` on invites
  that didn't come from creating or listing.
- A guild can have at most 1,000 invites by default, its custom invite URL
  included. Creating invites is limited to 20 per minute per channel, and
  reading the audit log to 20 requests per 10 seconds per guild; fluxer.py waits
  out rate limits for you.
- Fluxer has no invite target types (stream or embedded application invites),
  so there's no `target_type` or `target_user`.
- `on_audit_log_entry_create` fires only for guilds in the cache.
