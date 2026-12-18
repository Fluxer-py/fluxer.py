---
icon: lucide/library
---

# API reference

Every public class, function, attribute and method in fluxer.py, generated from
the library's own docstrings. For explanations and examples, see the
[Guide](../guide/index.md).

Everything listed under `fluxer.` can be imported from the top-level package
(`fluxer.Message`). Names shown with a longer path, such as
`fluxer.fluxer_models.BanEntry`, are returned by the library but not exported at
the top level, so you rarely need to import them yourself.

## Sections

| Section | What's in it |
| --- | --- |
| [Clients](clients.md) | `Client`, `AutoShardedClient`, `ShardInfo` |
| [Event reference](events.md) | Every `on_*` event and its arguments |
| [Exceptions](exceptions.md) | `FluxerException` and the HTTP and gateway errors |
| [Utilities](utilities.md) | Snowflake, time and markdown helpers, `setup_logging`, `HTTPClient`, `__version__` |
| [Abstract base classes](abc.md) | `Snowflake`, `Messageable`, `GuildChannel`, ... |
| [Guilds](guild.md) | `Guild`, bans, vanity URLs, discovery |
| [Channels](channels.md) | `Channel`, the one class for every channel type |
| [Threads and forums](threads-forums.md) | Thread metadata and members, forum tags and posts |
| [Messages](messages.md) | `Message`, `PartialMessage`, references, snapshots, attachments |
| [Users and members](users-members.md) | `User`, `GuildMember`, profiles, relationships |
| [Roles](roles.md) | `Role` |
| [Emojis and reactions](emojis-reactions.md) | `Emoji`, `PartialEmoji`, `Reaction` |
| [Stickers](stickers.md) | `Sticker` |
| [Webhooks](webhooks.md) | `Webhook`, `WebhookMessage` |
| [Invites](invites.md) | `Invite` and its partial objects |
| [Audit logs](audit-logs.md) | `AuditLogEntry` and its changes |
| [Voice](voice.md) | `VoiceClient`, `FFmpegPCMAudio`, `VoiceState`, calls |
| [Activities and presence](activities-presence.md) | Activities and `CustomStatus` |
| [Assets](assets.md) | `Asset` |
| [Search](search.md) | Message search results and filters |
| [Account and application](account.md) | `AppInfo`, user settings and other account models |
| [Raw event payloads](raw-events.md) | Payloads for `on_raw_*` events and Fluxer-only events |
| [Data classes](data-classes.md) | `Embed`, `File`, `Colour`, `AllowedMentions`, `Object` |
| [Permissions and flags](permissions-flags.md) | `Permissions`, overwrites, message and channel flags |
| [Enumerations](enums.md) | `ChannelType`, `MessageType`, `Status`, ... |
| [`fluxer.ext.commands`](ext/commands/bot.md) | `Bot`, `Context`, commands, cogs, checks, converters, help, errors |
| [`fluxer.ext.tasks`](ext/tasks.md) | `loop` and `Loop` |

## Aliases

fluxer.py keeps the equivalent class names as aliases. They
are the same object as the class they point to, so the reference documents
them only once.

| Alias | Same as | Import from |
| --- | --- | --- |
| `TextChannel`, `VoiceChannel`, `CategoryChannel`, `DMChannel`, `GroupChannel`, `Thread`, `ForumChannel` | [`Channel`][fluxer.Channel] | `fluxer.channel` |
| `Member` | [`GuildMember`][fluxer.GuildMember] | `fluxer.member` |
| `ClientUser`, `BaseUser` | [`User`][fluxer.User] | `fluxer.user` |
| `Profile` | [`UserProfile`][fluxer.UserProfile] | `fluxer.user` |
| `Color` | [`Colour`][fluxer.Colour] | `fluxer` |
| `AuditLogDiff` | [`AuditLogChange`][fluxer.audit_logs.AuditLogChange] | `fluxer.audit_logs` |
| `VoiceChannelConverter`, `CategoryChannelConverter`, `ForumChannelConverter` | [`TextChannelConverter`][fluxer.ext.commands.TextChannelConverter] | `fluxer.ext.commands` |
| `ColorConverter` | [`ColourConverter`][fluxer.ext.commands.ColourConverter] | `fluxer.ext.commands` |
| `fluxer.Bot`, `fluxer.Cog` | [`commands.Bot`][fluxer.ext.commands.Bot], [`commands.Cog`][fluxer.ext.commands.Cog] | `fluxer` |
