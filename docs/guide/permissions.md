---
icon: lucide/key-round
---

# Permissions

A permission lets a member do one thing in a guild, such as send a message or
ban someone. Roles grant permissions guild-wide, and channel overwrites change
them for one channel. This page covers the
[`Permissions`][fluxer.Permissions] bit flags, channel overwrites, and working
out what a member can actually do. Roles themselves are on the
[Roles](roles.md) page, and channels on the [Channels](channels.md) page.

## Permission bits

[`fluxer.Permissions`][fluxer.Permissions] is an `IntFlag`: each member is one
bit of a 64-bit mask. Combine bits with `|` and test them with `&`:

```py
perms = fluxer.Permissions.VIEW_CHANNEL | fluxer.Permissions.SEND_MESSAGES

if perms & fluxer.Permissions.SEND_MESSAGES:
    print("can send")

perms |= fluxer.Permissions.ATTACH_FILES       # add a bit
perms &= ~fluxer.Permissions.ATTACH_FILES      # remove it

fluxer.Permissions(0)                          # no permissions
fluxer.Permissions(role.permissions)           # wrap a raw integer
int(perms)                                     # back to an integer
```

To test several bits at once, compare against the combined value:

```py
needed = fluxer.Permissions.KICK_MEMBERS | fluxer.Permissions.BAN_MEMBERS
if perms & needed == needed:
    ...
```

To list the names of the bits set in a mask:

```py
names = [p.name for p in fluxer.Permissions if p in perms]
```

### Available permissions

These are the bits Fluxer defines. Fluxer drops any other bit you send.

| Permission | Bit | Allows |
| --- | --- | --- |
| `CREATE_INSTANT_INVITE` | 0 | Create invites |
| `KICK_MEMBERS` | 1 | Remove members from the guild |
| `BAN_MEMBERS` | 2 | Ban and unban members |
| `ADMINISTRATOR` | 3 | Every permission; ignores channel overwrites |
| `MANAGE_CHANNELS` | 4 | Create, edit, reorder and delete channels |
| `MANAGE_GUILD` | 5 | Edit guild settings, invites, the vanity URL and discovery |
| `ADD_REACTIONS` | 6 | Add new reactions |
| `VIEW_AUDIT_LOG` | 7 | Read the audit log |
| `PRIORITY_SPEAKER` | 8 | Priority speaker in voice (enforced by the client app) |
| `STREAM` | 9 | Share screen or camera in voice |
| `VIEW_CHANNEL` | 10 | See a channel |
| `SEND_MESSAGES` | 11 | Send messages, create forum posts, publish own announcements |
| `SEND_TTS_MESSAGES` | 12 | Send text-to-speech messages |
| `MANAGE_MESSAGES` | 13 | Delete others' messages and reactions, bulk delete |
| `EMBED_LINKS` | 14 | Have links expanded into embeds |
| `ATTACH_FILES` | 15 | Attach files |
| `READ_MESSAGE_HISTORY` | 16 | Read messages older than the guild's history cutoff |
| `MENTION_EVERYONE` | 17 | Use `@everyone` and `@here` |
| `USE_EXTERNAL_EMOJIS` | 18 | Use emojis from other guilds |
| `CONNECT` | 20 | Join voice channels |
| `SPEAK` | 21 | Talk in voice channels |
| `MUTE_MEMBERS` | 22 | Mute others in voice |
| `DEAFEN_MEMBERS` | 23 | Deafen others in voice |
| `MOVE_MEMBERS` | 24 | Move or disconnect others in voice |
| `USE_VAD` | 25 | Voice activity detection (enforced by the client app) |
| `CHANGE_NICKNAME` | 26 | Change your own nickname |
| `MANAGE_NICKNAMES` | 27 | Change others' nicknames |
| `MANAGE_ROLES` | 28 | Manage roles below your highest role, edit channel overwrites |
| `MANAGE_WEBHOOKS` | 29 | Manage webhooks, follow announcement channels |
| `MANAGE_EXPRESSIONS` | 30 | Edit and delete emojis and stickers others created |
| `MANAGE_THREADS` | 34 | Archive, lock, rename and delete threads |
| `CREATE_PUBLIC_THREADS` | 35 | Start public and announcement threads |
| `CREATE_PRIVATE_THREADS` | 36 | Start private threads |
| `USE_EXTERNAL_STICKERS` | 37 | Use stickers from other guilds |
| `SEND_MESSAGES_IN_THREADS` | 38 | Send messages in threads |
| `MODERATE_MEMBERS` | 40 | Time out members |
| `CREATE_EXPRESSIONS` | 43 | Create emojis and stickers, edit or delete your own |
| `PIN_MESSAGES` | 51 | Pin and unpin messages |
| `BYPASS_SLOWMODE` | 52 | Ignore slowmode |
| `UPDATE_RTC_REGION` | 53 | Change a voice channel's region |
| `VIEW_CHANNEL_MEMBERS` | 54 | See a channel's member list |

Two names are aliases of another bit: `CREATE_INVITE` is
`CREATE_INSTANT_INVITE`, and `USE_VOICE_ACTIVITY_DETECTION` is `USE_VAD`.
Aliases work everywhere a name does, including overwrite keywords and command
checks.

The four thread bits and `VIEW_CHANNEL_MEMBERS` are feature-gated on Fluxer.
fluxer.py declares the features on every role and channel request, so bots can
set them like any other bit.

## Permissions on roles

`role.permissions` is a plain integer. Wrap it in `fluxer.Permissions` to test
it, and pass `int()` of a mask when you create or edit a role:

```py
if fluxer.Permissions(role.permissions) & fluxer.Permissions.ADMINISTRATOR:
    print(f"{role.name} is an admin role")

perms = fluxer.Permissions(role.permissions) | fluxer.Permissions.MANAGE_MESSAGES
await role.edit(permissions=int(perms))

await guild.create_role(name="Muted", permissions=0)
```

A member's guild permissions are the `@everyone` role's permissions plus those
of every role they have. Creating roles, giving them to members and the role
hierarchy are on the [Roles](roles.md) page.

## Channel overwrites

An overwrite changes the permissions of one role or one member in one channel.
Each permission in an overwrite is allowed (`True`), denied (`False`) or left
alone (`None`).

### Reading overwrites

```py
overwrite = channel.overwrites_for(member)    # or a Role
print(overwrite.send_messages)                # True, False or None

for record in channel.overwrites:
    print(record.id, record.type, record.allow, record.deny)
```

[`overwrites_for()`][fluxer.Channel.overwrites_for] returns an editable
[`PermissionOverwrite`][fluxer.PermissionOverwrite], or an empty one when the
target has no overwrite. [`channel.overwrites`][fluxer.Channel.overwrites] is a
list of read-only
[`ChannelPermissionOverwrite`][fluxer.ChannelPermissionOverwrite] records, with
`allow` and `deny` as `Permissions` and `type` as a
[`PermissionOverwriteType`][fluxer.PermissionOverwriteType] (`ROLE` or
`MEMBER`). Call `record.to_overwrite()` to get an editable copy. Both read the
cache and make no request.

`channel.permission_overwrites` holds the raw payload dicts, with the masks as
decimal strings.

### Building an overwrite

Permission names are the lowercase `Permissions` names. Set them in the
constructor or as attributes:

```py
overwrite = fluxer.PermissionOverwrite(send_messages=False, add_reactions=False)
overwrite.view_channel = True
overwrite.add_reactions = None     # no longer overridden

overwrite.update(attach_files=True, embed_links=True)

allow, deny = overwrite.pair()     # two Permissions masks
overwrite = fluxer.PermissionOverwrite.from_pair(allow, deny)
overwrite.is_empty()
```

An unknown name raises `ValueError` in the constructor and `update()`, and
`AttributeError` as an attribute. A value other than `True`, `False` or `None`
raises `TypeError`.

### Setting and removing overwrites

[`set_permissions()`][fluxer.Channel.set_permissions] takes either permission
keywords or a complete `overwrite`, and replaces the target's whole overwrite.
You need `MANAGE_ROLES` in the channel.

```py
await channel.set_permissions(member, send_messages=False)
await channel.set_permissions(role, overwrite=fluxer.PermissionOverwrite(view_channel=True))

await channel.set_permissions(role, overwrite=None)    # delete the overwrite
```

Because the overwrite is replaced, change one permission by reading the current
overwrite first:

```py
overwrite = channel.overwrites_for(role)
overwrite.send_messages = False
await channel.set_permissions(role, overwrite=overwrite)
```

Lock a channel for everyone by targeting the `@everyone` role:

```py
everyone = guild.default_role
overwrite = channel.overwrites_for(everyone)
overwrite.send_messages = False
await channel.set_permissions(everyone, overwrite=overwrite)
```

The target can be a `Role`, a `GuildMember` or a `User`. A bare ID needs
`type`:

```py
await channel.set_permissions(
    role_id,
    type=fluxer.PermissionOverwriteType.ROLE,
    send_messages=False,
)
```

`set_permissions()` updates `channel.permission_overwrites` in place when the
request succeeds.

### Overwrites on new channels

Every `guild.create_*` channel method takes `overwrites`, a mapping of roles or
members to `PermissionOverwrite`:

```py
staff = await guild.create_text_channel(
    "staff",
    overwrites={
        guild.default_role: fluxer.PermissionOverwrite(view_channel=False),
        moderators: fluxer.PermissionOverwrite(view_channel=True),
        me: fluxer.PermissionOverwrite(view_channel=True),   # the bot's GuildMember
    },
)
```

Keys are `Role` objects (role overwrites) or members and users (member
overwrites), not bare IDs. Without `overwrites`, a channel in a category copies
the category's overwrites. See [Channels](channels.md#creating-channels).

## Effective permissions

[`channel.permissions_for()`][fluxer.Channel.permissions_for] works out what a
member can do in a channel:

```py
perms = channel.permissions_for(member)
if perms & fluxer.Permissions.SEND_MESSAGES:
    ...
```

It follows Fluxer's computation, using the cached guild, roles and overwrites,
with no request:

1. The guild owner has every permission.
2. Otherwise start with `@everyone`'s permissions and add every role the member
   has. With `ADMINISTRATOR`, the member has every permission and overwrites
   don't apply.
3. Apply the `@everyone` overwrite, then the member's role overwrites combined
   (an allow on one role beats a deny on another), then the member's own
   overwrite. Each step removes denied bits before adding allowed ones.

A thread has no overwrites of its own, so `permissions_for()` on a thread uses
its parent channel.

It takes a `GuildMember`, or a `User` that it looks up in the guild's member
cache. It raises `RuntimeError` when something it needs isn't cached: the
member (with an incomplete member cache), the guild owner, one of the member's
roles, or a thread's parent. Pass a `GuildMember` when you can:

```py
member = guild.get_member(user_id) or await guild.fetch_member(user_id)
perms = channel.permissions_for(member)
```

Unlike the equivalent, there is no guild-wide `member.guild_permissions`. Combine
the role masks yourself:

```py
def guild_permissions(member, guild):
    if member.user.id == guild.owner_id:
        return fluxer.Permissions((1 << 64) - 1)   # what permissions_for() returns
    mask = 0
    for role_id in (guild.id, *member.roles):
        role = guild.get_role(role_id)
        if role is not None:
            mask |= role.permissions
    return fluxer.Permissions(mask)
```

Timeouts aren't part of the mask. A member whose `communication_disabled_until`
is in the future keeps their permissions, but Fluxer refuses their messages,
reactions, typing, nickname changes and thread actions. Check it separately:

```py
until = fluxer.utils.parse_time(member.communication_disabled_until)
timed_out = until is not None and until > fluxer.utils.utcnow()
```

## The bot's own permissions

The bot is a member like any other. Get its member and pass it to
`permissions_for()`:

```py
me = guild.get_member(bot.user.id) or await guild.fetch_member(bot.user.id)
perms = channel.permissions_for(me)

if not perms & fluxer.Permissions.MANAGE_MESSAGES:
    await channel.send("I need Manage Messages to do that.")
```

Checking first avoids a `fluxer.Forbidden` error, but the API stays the
authority: catch `Forbidden` anyway, because the cache can be out of date.

## Permission checks in commands

`ext.commands` has decorators that check permissions before a command runs.
They take lowercase permission names:

```py
@bot.command()
@commands.has_permissions(manage_messages=True)
@commands.bot_has_permissions(manage_messages=True)
async def clear(ctx, amount: int):
    await ctx.channel.purge(limit=amount)
```

`has_permissions` and `bot_has_permissions` include the channel's overwrites;
`has_guild_permissions` and `bot_has_guild_permissions` use roles only. A failed
check raises [`MissingPermissions`][fluxer.ext.commands.MissingPermissions],
whose `missing_permissions` lists the names that failed. In a DM they fail with
a plain `CheckFailure`. See [Checks](../ext/commands/checks.md) for every check
and how to handle the errors.

## Things to know

- Pass `int(perms)` to `Guild.create_role()` and `Role.edit()`, not the
  `Permissions` value. They send `str(permissions)`, and on Python 3.10
  `str()` of a flag gives its name (`"Permissions.KICK_MEMBERS"`) instead of the
  number, which Fluxer rejects. Overwrites are converted for you.
- `Permissions` has no keyword constructor or per-permission attributes like
  the equivalent (`Permissions(send_messages=True)`, `perms.send_messages`), and no
  presets such as `all()` or `text()`. Use the flag members and `|`, `&`.
- Iterating a `Permissions` value (`for p in perms`) only works on Python 3.11
  and newer. Use `[p for p in fluxer.Permissions if p in perms]` to support
  3.10.
- For the guild owner and administrators, `permissions_for()` returns every one
  of the 64 bits, including bits Fluxer doesn't define. Don't pass that value
  back as a role or overwrite mask.
- `role.permissions` and `guild.permissions` are integers, not `Permissions`.
  `guild.permissions` is your own permission mask, but it is only filled from
  the current user's guild list and is usually `None`.
- `Channel.edit()` has no `overwrites` argument, and there is no way to sync a
  channel with its category. Set overwrites one target at a time with
  `set_permissions()`.
- You can't allow a permission you don't have yourself (unless you have
  `ADMINISTRATOR` or own the guild); Fluxer returns `MISSING_PERMISSIONS`.
- In a guild with the elevated MFA level, members other than the owner need
  two-factor authentication to use `KICK_MEMBERS`, `BAN_MEMBERS`,
  `ADMINISTRATOR`, `MANAGE_CHANNELS`, `MANAGE_GUILD`, `MANAGE_MESSAGES`,
  `MANAGE_ROLES`, `MANAGE_WEBHOOKS`, `MODERATE_MEMBERS` and `MANAGE_THREADS`,
  even though their mask includes them.
- The command checks fetch the guild, member, roles and channel over HTTP on
  every invocation, so they don't depend on the cache but do cost requests.
- In a thread, `has_permissions` and `bot_has_permissions` read the thread's
  own (empty) overwrites, so the parent channel's overwrites are ignored. Use
  `channel.permissions_for()` in the command body if that matters.
- `bot_has_permissions` and `bot_has_guild_permissions` raise
  `MissingPermissions`, not `BotMissingPermissions`.
- The [overview](overview.md#channel-permissions) has a shorter tour of the
  same channel permission helpers.
