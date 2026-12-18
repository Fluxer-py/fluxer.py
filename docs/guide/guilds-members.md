---
icon: lucide/users-round
---

# Guilds and members

A [`Guild`][fluxer.Guild] is a Fluxer community, and a
[`GuildMember`][fluxer.GuildMember] is a user inside one guild. `Member` (in
`fluxer.member`) is an alias of `GuildMember`. This page covers finding guilds
and members, editing members, timeouts, kicks and bans, user profiles, member
counts and discovery. Roles are on the
[Roles](roles.md) page, and the guild and member events on the
[Events](events.md#members-and-users) page.

## Getting guilds

The guilds the bot is in are cached from the gateway:

```py
bot.guilds                  # every cached guild
guild = bot.get_guild(guild_id)
guild = message.guild       # or ctx.guild in a command, None in DMs
```

`await bot.fetch_guild(guild_id)` asks the API instead. The result is a
snapshot: it isn't added to the cache and carries no channels or members.

## Getting members

The member cache is usually incomplete. Fluxer sends only the members a bot
needs right away, so `get_member()` returning `None` doesn't mean the user
isn't in the guild. Fall back to the API:

```py
member = guild.get_member(user_id)
if member is None:
    member = await guild.fetch_member(user_id)   # raises NotFound if not a member
```

`bot.get_member(guild_id, user_id)` does the same cache lookup from the client.

`fetch_members()` returns one page of members in user ID order. Pass the last
ID as `after` to get the next page:

```py
after = None
while True:
    page = await guild.fetch_members(limit=1000, after=after)
    if not page:
        break
    for member in page:
        print(member.display_name)
    after = page[-1].id
```

To fill the cache from the gateway instead, use `bot.request_guild_members()`.
[Caching](caching.md#guild-collections-and-membership-completeness) explains how
that works and when `guild.member_cache_complete` becomes true.

In commands, `ctx.author` is a `GuildMember` when Fluxer sent the membership
with the message, otherwise a `User`. `await ctx.fetch_author()` always returns
the member in a guild. A `fluxer.GuildMember` annotation fetches the member from
an ID or mention:

```py
@bot.command()
async def whois(ctx, member: fluxer.GuildMember):
    await ctx.send(f"{member.display_name} joined at {member.joined_at}")
```

## Member data

A member wraps a [`User`][fluxer.User] (`member.user`) and passes through its
account fields, such as `username`, `bot` and `avatar_url`. A member compares
equal to the user with the same ID.

```py
member.display_name       # nickname, else the account display name
member.nick               # None when no nickname is set
member.roles              # role IDs, without @everyone
member.joined_at          # ISO 8601 string
member.guild_id
member.display_avatar     # the guild avatar if set, else the account avatar
```

`member.roles` holds IDs, not `Role` objects. Look them up with
`guild.get_role()`, or check one with `member.has_role(role.id)`. A member has
no `guild` attribute; use `bot.get_guild(member.guild_id)`.

## Editing members

[`GuildMember.edit()`][fluxer.GuildMember.edit] sends only the arguments you
pass:

```py
await member.edit(nick="Ada", reason="Requested")
await member.edit(nick=None)                      # clear the nickname
await member.edit(mute=True, deaf=False)          # voice mute and deafen
await member.edit(channel_id=voice_channel.id)    # move to another voice channel
await member.edit(channel_id=None)                # disconnect from voice
```

`roles=` replaces the member's whole role list. To add or remove one role, use
`add_role()` and `remove_role()`, shown on the [Roles](roles.md#giving-and-taking-roles)
page.

`edit()` doesn't change the member you call it on. It returns a new
`GuildMember` with the result, and the cached member updates when the
`on_member_update` event arrives:

```py
member = await member.edit(nick="Ada")
```

Each change needs its own permission, and every change except `roles` also
needs a higher role than the member:

| Argument | Permission |
| --- | --- |
| `nick` | `MANAGE_NICKNAMES` |
| `roles` | `MANAGE_ROLES` |
| `mute` | `MUTE_MEMBERS` |
| `deaf` | `DEAFEN_MEMBERS` |
| `channel_id` | `MOVE_MEMBERS`, plus `VIEW_CHANNEL` and `CONNECT` in the destination |
| `communication_disabled_until` | `MODERATE_MEMBERS` |

## Timeouts

A timed-out member can't send messages, react, start typing, change their
nickname or use threads until the timeout ends. Fluxer stores the end time in
`member.communication_disabled_until`, and
[`GuildMember.timeout()`][fluxer.GuildMember.timeout] sets it. `until` is an
ISO 8601 string:

```py
from datetime import timedelta

until = fluxer.utils.utcnow() + timedelta(hours=1)
await member.timeout(until=until.isoformat(), reason="Spam")

await member.timeout(until=None)    # end the timeout
```

Unlike `edit()`, `timeout()` updates `communication_disabled_until` on the
member you call it on. `member.edit(communication_disabled_until=...)` does the
same as a field of a larger edit.

`communication_disabled_until` can hold a past time, so compare it with the
current time to know whether a timeout is active:

```py
until = member.communication_disabled_until
timed_out = until is not None and fluxer.utils.parse_time(until) > fluxer.utils.utcnow()
```

While a timeout is active, `member.mute` is also `True`.

## Kicking

```py
await member.kick(reason="Breaking the rules")
await guild.kick(user_id, reason="Breaking the rules")
```

A kicked member can rejoin with an invite.

## Banning and unbanning

[`Guild.ban()`][fluxer.Guild.ban] bans by user ID, so it works on users who
aren't members. Fluxer removes a banned member from the guild.

```py
await guild.ban(user.id, reason="Raid", delete_message_seconds=3600)

# A temporary ban: Fluxer lifts it after the duration
await guild.ban(user.id, ban_duration_seconds=7 * 24 * 3600, reason="Cooldown")

await member.ban(delete_message_days=1, reason="Spam")   # always permanent

await guild.unban(user.id, reason="Appeal accepted")
```

`delete_message_seconds` (up to 604800, 7 days) deletes the user's recent
messages in the guild. `delete_message_days` (0 to 7) is the older form, and
Fluxer ignores it when `delete_message_seconds` is set.
`ban_duration_seconds` is `0` for a permanent ban, or 60 to 63072000 (2 years).
Banning a user who is already banned replaces the ban, so you can turn a
permanent ban into a temporary one or extend it.

Ban and unban fire `on_member_ban(guild, user)` and
`on_member_unban(guild, user)`.

!!! warning
    [`GuildMember.ban()`][fluxer.GuildMember.ban] has no `ban_duration_seconds`.
    For a temporary ban, call `guild.ban(member.id, ban_duration_seconds=...)`.

## Vanity URL

A guild with the `VANITY_URL` feature can have a custom invite code:

```py
vanity = await guild.get_vanity_url()
print(vanity.code, vanity.uses)

vanity = await guild.update_vanity_url("my-community")
```

Both need `MANAGE_GUILD`. Fluxer lowercases the code and turns spaces into
hyphens. It must be 2 to 32 characters of `a-z`, `0-9` and inner hyphens, and
can't contain `fluxer`. `guild.vanity_url_code` holds the cached code.

## User profiles

[`Client.fetch_user_profile()`][fluxer.Client.fetch_user_profile] returns a
[`UserProfile`][fluxer.UserProfile] with the fields a plain user doesn't have,
such as the bio, pronouns and banner. Pass `guild_id` to include the user's
profile in that guild too:

```py
profile = await bot.fetch_user_profile(user.id, guild_id=guild.id)
print(profile.user.username, profile.bio, profile.pronouns)
print(profile.banner_url)
profile.guild_member            # the user's membership in that guild, if any
```

## Member and online counts

`guild.member_count` and `guild.online_count` come from the gateway and can go
stale. To refresh them, ask the gateway:

```py
await bot.request_guild_counts([guild.id, other_guild.id])
```

This only sends the request. When Fluxer answers, the cached guilds' counts are
updated and `on_guild_counts_update(payload)` fires with the raw payload. Fluxer
answers for at most 100 guilds per request, and leaves out guilds the session
isn't connected to or that take longer than 2 seconds.

Per-channel counts work the same way, with the answer in
`on_channel_member_counts_update(payload)`:

```py
await bot.request_channel_member_counts([channel.id], guild_id=guild.id)

@bot.event
async def on_channel_member_counts_update(payload):
    for entry in payload["counts"]:
        print(entry["channel_id"], entry["member_count"], entry["online_count"])
```

Only the first 25 channels are sent, and a channel is counted only when you
have `VIEW_CHANNEL` and `VIEW_CHANNEL_MEMBERS` in it. Both events are
[unmodelled dispatches](../api/events.md#fluxer-dispatch-events) that pass the
payload dict.

## Discovery

A guild can apply to be listed in Fluxer's discovery directory. Every call here
needs `MANAGE_GUILD`:

```py
status = await guild.discovery_status()
print(status.eligible, status.min_member_count, status.status)

application = await guild.apply_for_discovery(
    description="A community for Python developers on Fluxer",
    category_type=category,           # a discovery category number
    primary_language="en-US",
    custom_tags=["python", "bots"],
)
print(application.status)

await guild.edit_discovery_application(description="Python and bot development")
await guild.withdraw_discovery_application()
```

An application stays pending until an instance admin reviews it, unless the
guild is verified or partnered. The description must be 10 to 300 characters,
with at most 10 custom tags. Withdrawing an approved listing removes the guild
from discovery.

## Other guild helpers

```py
await guild.audit_logs()          # audit log entries, needs VIEW_AUDIT_LOG
await guild.invites()             # every invite, needs MANAGE_GUILD
await guild.transfer_ownership(member.id)   # owner only
guild.owner_id
guild.member_count
guild.default_role                # @everyone
guild.voice_states                # cached voice states
```

The full list of attributes and methods is in the [`Guild`][fluxer.Guild]
reference.

## Things to know

- Methods that take a user ID need the ID, not the object:
  `guild.ban(member.id)`, `guild.kick(member.id)`. Passing a member or user puts
  its name in the request URL and fails.
- There is no `Guild.edit()` yet. Fluxer's Modify guild route exists, but
  fluxer.py doesn't wrap it on the model.
- There is no `Guild.bans()` or `Guild.fetch_ban()`. Fluxer can list and get
  bans, and fluxer.py has a [`BanEntry`][fluxer.fluxer_models.BanEntry] model,
  but no method returns it yet.
- There is no bulk ban. Fluxer's HTTP API has no bulk ban route for bots.
- `update_vanity_url()` takes no `reason`, and can't remove the code.
- There is no `Guild.leave()`, `top_role`, `guild_permissions` or `move_to()`.
  Use `member.edit(channel_id=...)` to move a member, and
  `channel.permissions_for(member)` for permissions in a channel.
- A timeout can last at most 365 days. You can't time out a member with
  `ADMINISTRATOR`, or yourself.
- Nicknames are 1 to 32 characters. A member has at most 250 roles.
- In a guild with the elevated MFA level, kicking, banning, timeouts and role
  changes need an authenticator on the bot's application owner account.
  Without one, Fluxer rejects them with `TWO_FACTOR_REQUIRED`.
- `guild.join_discovery()` joins a listed guild without an invite, but Fluxer
  documents it for user accounts only, so a bot can't count on it.
- Kicks and bans share Fluxer's rate limit of 20 requests per 10 seconds per
  guild. Member edits have their own limit of 20 per 10 seconds.
