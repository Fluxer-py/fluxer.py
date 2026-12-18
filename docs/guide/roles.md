---
icon: lucide/shield-check
---

# Roles

A [`Role`][fluxer.Role] is a set of permissions, a colour and a place in the
guild's hierarchy. This page covers creating and editing roles, giving them to
members, and how the hierarchy works. Permission bits are explained on the
[Permissions](permissions.md) page, and members on the
[Guilds and members](guilds-members.md) page.

## Finding roles

Roles are cached with their guild:

```py
guild.roles                   # every cached role, @everyone included
role = guild.get_role(role_id)
everyone = guild.default_role # @everyone, whose ID is the guild ID

roles = await guild.fetch_roles()   # from the API, highest first
```

`role.is_default` is true for `@everyone`, and `role.mention` returns `<@&id>`.

A `fluxer.Role` annotation in a command turns an ID or `<@&id>` mention into a
role. It doesn't look roles up by name:

```py
@bot.command()
async def roleinfo(ctx, role: fluxer.Role):
    await ctx.send(f"{role.name}: position {role.position}, created {role.created_at:%Y-%m-%d}")
```

## Creating roles

```py
role = await guild.create_role(
    name="Moderator",
    permissions=int(fluxer.Permissions.KICK_MEMBERS | fluxer.Permissions.BAN_MEMBERS),
    color=0x3498DB,
    hoist=True,
    mentionable=True,
)
```

Fluxer creates every new role at position 1, just above `@everyone`. Without
`permissions`, the role copies the `@everyone` role's permissions. Without
`name`, it is called `new role`.

Fluxer's create route doesn't take `hoist` or `mentionable`, so when you pass
either one fluxer.py sends a second request to set them.

## Editing and deleting

[`Role.edit()`][fluxer.Role.edit] changes only the arguments you pass. It
doesn't update the role you call it on; it returns the updated role, and the
cached role updates when `on_guild_role_update` arrives:

```py
role = await role.edit(name="Senior moderator", color=0xE67E22, reason="Promotion")
role = await role.edit(permissions=int(role.permissions | fluxer.Permissions.MANAGE_MESSAGES))

await role.delete(reason="No longer used")
```

Deleting a role removes it from every member who has it.

On `@everyone` only `color` and `permissions` can change, and it can't be
deleted:

```py
await guild.default_role.edit(permissions=0)   # @everyone can do nothing by default
```

## Giving and taking roles

`add_role()` and `remove_role()` change one role and update `member.roles` in
place. They take the role's ID:

```py
await member.add_role(role.id, reason="Verified")
await member.remove_role(role.id)

if member.has_role(role.id):
    ...
```

To set every role at once, pass the full list of IDs to `edit()`. Roles left
out are removed:

```py
await member.edit(roles=[verified.id, artist.id])
await member.edit(roles=[])          # remove every role
```

`member.roles` holds role IDs and never includes `@everyone`. To get `Role`
objects, look them up in the guild:

```py
roles = [r for r in map(guild.get_role, member.roles) if r is not None]
```

## Hierarchy

Roles rank by `position`; a larger value ranks higher, and `@everyone` is always
at position 0. A member ranks as their highest role. You can only edit, delete,
give or take a role that ranks below your own highest role, even with
`MANAGE_ROLES`. The guild owner can manage every role.

Roles compare by hierarchy, so `sorted()` and `max()` work on them:

```py
def top_role(member, guild):
    roles = [r for r in map(guild.get_role, member.roles) if r is not None]
    return max(roles, default=guild.default_role)

me = guild.get_member(bot.user.id) or await guild.fetch_member(bot.user.id)
if top_role(me, guild) > role:
    await member.add_role(role.id)
```

Roles with the same `position` rank by age, older above newer. Comparing roles
from different guilds raises `ValueError`.

### Member list groups

A hoisted role (`hoist=True`) shows its members as a separate group in the member
list. By default the groups follow `position`. `hoist_position` sets the group's
place on its own, and `None` makes it follow `position` again:

```py
await role.edit(hoist=True, hoist_position=1)
await role.edit(hoist_position=None)
```

## Colours

`role.color` is an RGB integer, and `0` means no colour. `fluxer.Colour` (or
`fluxer.Color`) converts between forms:

```py
colour = fluxer.Colour(role.color)
print(str(colour), colour.to_rgb())     # "#3498db", (52, 152, 219)

await role.edit(color=fluxer.Colour.from_str("#e91e63").value)
await role.edit(color=fluxer.Colour.from_rgb(46, 204, 113).value)
```

Pass the integer (`.value`) to `create_role()` and `edit()`, not the `Colour`
object.

## Permissions on roles

`role.permissions` is the role's permission bit mask as an integer. Test and
combine it with [`fluxer.Permissions`][fluxer.Permissions]:

```py
if role.permissions & fluxer.Permissions.ADMINISTRATOR:
    print(f"{role.name} is an admin role")

perms = fluxer.Permissions.VIEW_CHANNEL | fluxer.Permissions.SEND_MESSAGES
await role.edit(permissions=int(perms))
```

A member's guild permissions are the `@everyone` permissions plus those of every
role they have. In a channel, overwrites then apply on top:
`channel.permissions_for(member)` computes the result. See
[Permissions](permissions.md) for the full list and for channel overwrites.

You can't grant a permission you don't have yourself, unless you own the guild.

## Things to know

- Member methods take role IDs: `member.add_role(role.id)`, `roles=[role.id]`.
  Passing a `Role` sends its name instead and fails.
- Wrap `Permissions` values in `int()` when you pass them to `create_role()` or
  `edit()`.
- `Guild.create_role()` has no `reason`, so the audit log entry has none.
- There is no way to reorder roles yet. Fluxer has a role positions route, but
  fluxer.py doesn't wrap it, and `Role.edit()` has no `position`.
- Role icons (`icon`, `unicode_emoji`) can't be set from fluxer.py.
  `role.unicode_emoji` is readable; the image icon hash isn't stored.
- `role.managed` is always `False`: Fluxer roles have no integration roles, and
  `RoleTags` is an empty placeholder.
- `has_role` and `has_any_role` checks in `ext.commands` take a role ID or a
  name.
- A guild has at most 250 roles by default, `@everyone` included, and a member
  at most 250 roles. Names are 1 to 100 characters.
- Creating roles is limited to 10 per minute per guild, and editing to 20 per 10
  seconds.
