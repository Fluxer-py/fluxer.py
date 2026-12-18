# Changelog

## [0.5.0-alpha.7] (development) - 2026-12-17

### Added

- Added `Attachment.refresh()`, `Attachment.url_expires_at` and `Client.refresh_attachment_urls()` to renew signed attachment URLs, which expire after about a day. `Attachment.read()`, `save()` and `to_file()` refresh a URL that is about to expire before downloading it
- Added Gateway sharding: `Client`/`Bot` take `shard_id` and `shard_count` to run one shard, and `AutoShardedClient`/`commands.AutoShardedBot` run several shards in one process with `shards`, `get_shard()`, `latencies`, `ShardInfo`, per-shard `change_presence(shard_id=...)` and the `on_shard_connect`, `on_shard_disconnect`, `on_shard_ready` and `on_shard_resumed` events; see the new "Sharding" docs page
- Added `HTTPException.request_id` from the response's `X-Request-ID` header, also shown in the error text for bug reports
- Added `Guild.shard_id`, and `before`, `after`, `limit` and `with_counts` on `HTTPClient.get_current_user_guilds()`
- Added message forwarding: `Message.forward()` and `PartialMessage.forward()`, with Fluxer's `attachments` and `embed_indices` to copy only some media, plus `MessageReferenceType`, `Message.to_reference()`, `MessageReference.from_message()` and `MessageReference.jump_url`; see the new "Messages" docs page
- Added `reference=` to `Channel.send()`, `Message.send()`, `Message.send_to_channel()` and the sends that go through them (`User.send()`, `GuildMember.send()`, `Context.send()`), taking a `Message`, `PartialMessage` or `MessageReference`
- Added forum and media channels: `Channel.create_post()` (returning a `ThreadWithMessage`), `ForumTag` with `create_tag()`, `edit_tag()`, `delete_tag()` and `get_tag()`, the forum fields (`available_tags`, `default_reaction_emoji`, `default_layout`, `default_sort_order`, `default_tag_setting`, `default_thread_slowmode_delay`, `member_ids_preview`), `is_forum` and `is_media()`, and the `ForumLayoutType` and `ForumOrderType` enums; see the "Threads" docs page
- Added `available_tags`, `default_reaction_emoji`, `default_layout`, `default_sort_order`, `default_tag_setting`, `require_tag`, `hide_media_download_options`, `pinned` and `applied_tags` to `Channel.edit()`
- Added Fluxer's thread search and forum post data: `Channel.search_threads()` (by name, tags, archive state and sort order, returning a `ThreadSearchResult`) and `Channel.fetch_post_data()` (the creator and first message of forum posts, as `ForumPostData`)
- Added guild channel creation: `Guild.create_text_channel()` (with `news=True` for announcement channels), `create_announcement_channel()`, `create_voice_channel()`, `create_category()` (and `create_category_channel()`), `create_forum()` (with `media=True` for media channels) and `create_link_channel()`, all taking `overwrites` and `reason`; see the new "Channels" docs page
- Added `Guild.default_role`, the @everyone role
- `HTTPClient.create_guild_channel()` accepts announcement, forum and media channel types and a `reason`
- Added announcement channels: `Message.publish()` (and `PartialMessage.publish()`), `Channel.follow()` returning the follower `Webhook`, `Channel.follower_stats()`, `Message.fetch_crosspost_source()`, `Channel.is_announcement` and `is_news()`, and `edit(type=...)` to convert between text and announcement channels; see the "Messages" docs page
- Added the `MessageFlags.crossposted`, `is_crossposted` and `source_message_deleted` flags, the `MessageType` enum, and `Webhook.type` (`WebhookType`), `source_guild` and `source_channel`
- Added webhook threads: `Webhook.send()` takes `thread`, and `thread_name` and `applied_tags` to create a forum post; `edit_message()`, `delete_message()`, `execute_github()` and `execute_slack()` take `thread`, and the new `Webhook.fetch_message()` does too. A `WebhookMessage` sent into a thread edits and deletes in that thread
- Added `ChannelFlags` with `pinned`, `require_tag` and `hide_media_download_options`, the `fluxer.channel.ForumChannel` alias and `commands.ForumChannelConverter`
- Added `Client.fetch_invite()` (and `HTTPClient.get_invite()`), which fetches an invite by its code or link without using it up, and `commands.BadInviteArgument`
- Added `Context.invoked_subcommand`, `Context.subcommand_passed` and `Context.invoked_parents`, and `Command.__call__()` for calling a command's callback with its cog
- Added `ignored_events=` to `Client`, `Bot` and the sharded clients, and `Client.ignored_events`: Fluxer's Identify event filter, which replaces intents for receiving fewer events (for example `["TYPING_START"]`)
- Added `Cog.cog_check()`, a check for every command and subcommand of a cog, and `Cog.bot_check()` and `Cog.bot_check_once()`, which add a global check while the cog is loaded; the help command hides commands whose `cog_check` fails
- Added `commands.Range` and `commands.RangeError`: annotate a parameter as `Range[int, 1, 10]`, `Range[float, None, 1.0]` or `Range[str, 3, 20]` to limit a number or the length of text; type checkers see the plain type
- Added `Command.reinvoke()` and `Group.reinvoke()`, which `Context.reinvoke()` uses, and `Command.parents`, `root_parent` and `full_parent_name`
- Command parameters annotated as `fluxer.Message`, `fluxer.Invite` or `fluxer.PartialEmoji` now use `MessageConverter`, `InviteConverter` and `PartialEmojiConverter`, and `EmojiConverter` also finds an emoji by name

### Changed

- `Message.type` is now a `MessageType` when Fluxer sends a known type; it is an `IntEnum`, so comparisons with integers still work
- Flag objects (`MessageFlags`, `AttachmentFlags`, `ChannelFlags`, ...) now compare equal by value, also to a plain `int`
- `MessageReference.type` is now a `MessageReferenceType` (an `IntEnum`, so comparisons with `0` and `1` still work), and `MessageReference.message_id` is None for a reference without a message, such as on a `CHANNEL_FOLLOW_ADD` system message
- The default instance is now `https://fluxer.com`, following Fluxer's move from `fluxer.app`: discovery reads `https://fluxer.com/.well-known/fluxer`, and `fluxer.http.DEFAULT_API_URL` is `https://fluxer.com/api/v1`. Bots that pass no `instance_url` or `api_url` need no change; replace any hardcoded `api.fluxer.app` or `gateway.fluxer.app` URL before 1 November 2027
- `AutoShardedClient` without a `shard_count` counts the bot's guilds at startup and uses enough shards to keep each at or under 2,000, because Fluxer's `/gateway/bot` always recommends 1
- Guild commands (`request_guild_members()`, `request_lazy_members()`, `request_guild_counts()`, `request_channel_member_counts()`) and voice connections go through the shard that owns the guild
- Global checks stop at the first one that fails, like command checks already did, and `Command.can_run()` sets `ctx.command` to the command being checked while its checks run (the help command used to leave it as `help`). A failed command check's `CheckFailure` now names the command

### Fixed

- `commands.Bot` passes `max_private_channels` on to `Client` instead of ignoring it
- An `errors` value in an error response that isn't the documented list no longer crashes while the exception is built, which used to hide the original API error
- `InviteConverter` works: it fetches the invite and raises `BadInviteArgument` when the code doesn't resolve, instead of always failing with `CommandInvokeError`
- `EmojiConverter` (and a `fluxer.Emoji` annotation) accepts the `<:name:id>` and `<a:name:id>` text a user gets by typing the emoji, and raises `EmojiNotFound` instead of `BadArgument` for anything it can't find
- `PartialEmojiConverter` raises `BadArgument` for broken markup such as `<:name:abc>` instead of an unhandled `ValueError`
- `BadUnionArgument.param` is now the `inspect.Parameter` that failed instead of the string `"argument"`; `run_converter()` takes an optional `param`
- A command callback receives the context in its first parameter (after `self` in a cog) whatever the parameter is called, instead of only when it is named `ctx`
- `Context.invoke()` passes the cog to commands defined in a cog, and no longer overwrites `ctx.command`, `ctx.args` and `ctx.kwargs`
- `Cog.cog_before_invoke()` and `cog_after_invoke()` are now called, the module-level `commands.before_invoke()` and `commands.after_invoke()` decorators work, and a command hook defined in a cog receives the cog as `self`
- `max_concurrency` no longer frees a slot it never took, which raised the limit every time a check, cooldown or `MaxConcurrencyReached` rejected a command
- A `tasks.loop` read through an instance (such as a cog's `self.my_loop`) is now stored on that instance, so `start()` and `cancel()` act on the same loop instead of a fresh copy on every read
- `Loop.restart()` now waits for the cancelled run to finish and then starts again, instead of raising `RuntimeError: Task is already launched` and leaving the loop stopped
- `Loop.start()` resets `current_loop` and `failed()`, so a finished `count` loop runs its full count again
- `Context.reinvoke()` works like the equivalent: it skips checks, cooldowns, concurrency limits and the error handlers, honours `call_hooks` and `restart`, and reads the arguments again from the message, so a reinvoked command gets its arguments instead of raising `MissingRequiredArgument`. With `restart=False` it reads only the current command's arguments again, from their start, and the context's parsing state is put back afterwards
- `Bot.add_cog()` awaits `cog_load()` before registering anything, so a `cog_load()` that raises no longer leaves the cog's commands and listeners half-added; a name clash that appears while `cog_load()` runs calls `cog_unload()` and raises
- A cog subclass that redefines a command or listener method replaces the parent's instead of registering both, which raised `CommandRegistrationError`
- On Python 3.10, a converter instance (such as `clean_content()`) or `Greedy[...]` annotation in a module with `from __future__ import annotations` no longer makes every annotation of the command fall back to plain text
- The example bots' `requirements.txt` now install the rework from GitHub instead of looking up `fluxer.py>=0.5.0` on PyPI, and every example reads the token from the `FLUXER_TOKEN` environment variable instead of a hard-coded string

### Breaking

- `Channel.flags` is now a `ChannelFlags` instead of an `int`; it still compares equal to the integer mask, but bit operations need `int(channel.flags)`, or use its `pinned`, `require_tag` and `hide_media_download_options` properties
- `ShardInfo` is no longer a dataclass built from `id` and `shard_count`; get it from `AutoShardedClient.get_shard()` or `shards` instead of constructing it
- An `int` command parameter now takes the number as written, so negative numbers work and mentions such as `<@123>` fail with `BadArgument`; annotate the parameter with `commands.IDConverter` (or `fluxer.User`, `fluxer.Role`, ...) if it should accept a mention
- Groups with the default `invoke_without_command=False` now run their checks and callback before a matched subcommand, and run their callback instead of raising `CommandNotFound` when no subcommand matches; pass `invoke_without_command=True` to keep a matched subcommand running on its own
- Before-invoke hooks now run in the order command, cog, bot (the bot's hook used to run first), and after-invoke hooks run even when the callback fails; check `ctx.command_failed` in an after hook that should only act on success
- `commands.before_invoke()` and `commands.after_invoke()` now take the hook and return a decorator, like the equivalent; they used to mark the decorated function itself and had no effect
- `Command.params` now leaves out `self` and the context, like `clean_params`; a callback with no parameters must now take the context
- A task loop without an `error` handler now logs each exception on the `fluxer.ext.tasks` logger instead of dropping it silently; register an `error` handler to replace the logging
- `tasks.loop()` raises `ValueError` for `count` of 0 or less and for a negative interval, and `before_loop`, `after_loop` and `error` raise `TypeError` for a function that isn't `async def`
- `Context.reinvoke()` raises `ValueError` for a context without a command instead of returning `None`, and raises errors to the caller instead of sending them to the error handlers
- `Command.can_run()` raises `DisabledCommand` for a disabled command before running any check, like the equivalent, so help listings that verify checks leave disabled commands out
- `Bot.remove_cog()` awaits `cog_unload()` after removing the cog's commands, listeners and global checks (it used to run first), and removes them even if `cog_unload()` raises
- A cog command or listener method whose name starts with `cog_` or `bot_`, or a command wrapped in `staticmethod`, raises `TypeError` when the class is defined; pass the command name instead, as in `@commands.command(name="bot_info")`
- `Cog.listener()` raises `TypeError` when used without parentheses or on a function that isn't `async def`; it used to accept both, and without parentheses the method was silently replaced
- Removed the empty `fluxer.shard.Shard`, `EventType` and `EventItem` placeholders from the module's exports; they did nothing, so drop any imports of them

### Documentation

- Added an API reference to the docs site, generated from the docstrings with mkdocstrings: one page per area (clients, models, data classes, enums, exceptions, `fluxer.ext.commands`, `fluxer.ext.tasks`), with summary tables, signatures, cross-reference links and an aliases table
- Reorganised the docs site into "Getting started", "Guide" and "API reference" tabs with landing pages, and added hover tooltips for common terms; old page URLs redirect to the new ones
- Added an event reference page listing every event with its arguments, and a check that fails when a public class or function is missing from the API reference
- Rewrote the docstrings across the whole package so the API reference says what each attribute, property and method does, which permissions it needs, which errors it raises and where it differs from the equivalent
- Added a migration guide page for bots ported from other libraries
- Added guide pages for guilds and members, roles, emojis and stickers, webhooks, invites and audit logs, embeds and files, permissions, voice, presence and utilities, linked from the matching API reference pages, and an "Extensions" section with guides for `fluxer.ext.commands` (commands, converters, checks, cogs, the help command and errors) and `fluxer.ext.tasks`
- The docs now build with Zensical 0.1, which needs Python 3.11 or newer; the docs dependencies are skipped on Python 3.10
- Documented custom command prefixes on the "Quick Start" page: prefix lists, `commands.when_mentioned_or()`, sync or async prefix functions for per-community prefixes, and overriding `Bot.get_prefix()`
- Added an "Installation" page covering the rework install, the `voice` and `rich` extras, ffmpeg and keeping the bot token in an environment variable, and the "Quick Start" example now reads the token from `FLUXER_TOKEN`
- Extended the "Messages" guide with sending, editing and deleting, `history()`, `purge()` and `delete_messages()`, pins, the typing indicator and message search
- Extended the "Channels" guide with getting, editing and deleting channels and DMs, and the "Guilds and members" guide with `fetch_user_profile()`, `request_guild_counts()`, `request_channel_member_counts()` and guild discovery
- Fixed the heading levels on the "Library overview" page and added guide links to the data classes, exceptions and search reference pages
- Added a "Running your bot" guide page covering `run()` and `start()`, `setup_hook()`, running next to other asyncio code, `close()`, reconnects, `max_retries`, `retry_forever` and `instance_url`
- Added "Examples" and "FAQ" pages to "Getting started", and a "Changelog" tab that shows this file
- Documented `fluxer.utils.TimestampStyle` and `fluxer.__version__` on the "Utilities" reference page
- The docs and docstrings now call the matching name or behavior in the library fluxer.py is modeled on "the equivalent" ("The equivalent name for `is_announcement`", "unlike the equivalent"); the migration page explains the term, and longer comparisons sit in boxes on the guide pages

## [0.5.0-alpha.6] (development) - 2026-11-20

### Added

- Gateway events now use the equivalent names and arguments wherever Fluxer has the feature, with many new events (reactions, raw message events, guild availability, channels, members, presence, typing, invites, audit log, connection and debug events); see the "Events" docs page for the full list
- Added threads: thread events and caching, `Channel.create_thread()`, `Message.create_thread()`, `edit()`, `join()`, `leave()`, `add_user()`, `remove_user()`, `fetch_members()`, `archived_threads()`, `Guild.active_threads()`, `commands.ThreadConverter` and the thread permissions; see the new "Threads" docs page
- Added `Channel.edit()` and `Channel.delete()`
- Added member presence: `GuildMember.status`, `activity`, `activities`, `custom_status`, `is_on_mobile()` and `is_afk()`, with the `Status` enum and `CustomStatus` model
- Added `on_error`, `on_command` and `on_command_completion`, `Context.command_failed`, `Context.cog`, `Command.has_error_handler()` and `Cog.has_error_handler()`, and `on_command_error` listeners and `cog_command_error` now receive command errors
- Added the `allowed_mentions` option to `Client` and `Bot`, `AllowedMentions.merge()`, and `mention_author` on sends and replies
- Added coloured console logging set up by `run()` (with an optional `rich` extra), `fluxer.utils.setup_logging()`, and log messages for requests, rate limits and reconnects
- Added cog `command_attrs`, such as `class Admin(commands.Cog, command_attrs=dict(hidden=True))`
- Added `fluxer.utils.parse_time()` and top-level exports for `Invite`, `AuditLogEntry` and the raw event payload classes, and `Client.dispatch()` now resolves `wait_for()` calls

### Changed

- `Embed.timestamp` accepts a `datetime` or an ISO8601 string and is sent as UTC ISO8601
- Guilds in the startup burst after `on_ready` fire `on_guild_available` instead of `on_guild_join`, and reorders fire one update event per changed channel or role
- `AllowedMentions` fields left unset turn off when `users` or `roles` is a list, as Fluxer requires
- Permission writes now declare Fluxer's `channel_threads` feature, so user accounts can set the thread permission bits

### Fixed

- `@command.error` handlers in cogs, global checks and failing `@bot.check_once` checks now work as documented
- A cog without its own docstring no longer shows the base `Cog` docstring in help
- `Channel.permissions_for()` on a thread now uses the parent channel's permissions, as Fluxer does

### Breaking

- `on_command_error` now also runs after a command's own `@command.error` handler, like the equivalent; to skip handled errors, start it with `if ctx.command and ctx.command.has_error_handler(): return`
- Exceptions raised in a command body reach error handlers wrapped in `CommandInvokeError`; use `error.original` for the exception
- Events that passed raw payload dicts now pass models, and `on_member_remove`, `on_message_delete` and `on_message_edit` fire only for cached objects; use the `on_raw_*` events or `on_<name>_data` for every payload, and see the "Events" docs page for each signature
- `on_message_edit` receives `(before, after)` and `on_voice_state_update` receives `(member, before, after)`; update the handler signatures
- `on_guild_remove` no longer fires when a guild becomes unavailable; listen to `on_guild_unavailable` for that
- `Embed.timestamp` is an aware `datetime` instead of a string; use `embed.timestamp.isoformat()` where a string is needed

## [0.5.0-alpha.5] (development) - 2026-10-09

### Added

- Added `Client.latency` (and `Bot.latency`), the gateway heartbeat round-trip time in seconds
- `GuildMember` can now be used wherever a `User` is expected: account attributes (`username`, `bot`, `avatar_url`, ...) and `send()`/`create_dm()` delegate to `member.user`
- Added `Context.fetch_author()`, which returns the author's `GuildMember` from the cache or over HTTP
- Added documented fields that models were missing: `Role.unicode_emoji`, `Sticker.nsfw`, `Message.channel_type`/`nicks`/`mention_here` (Message Create), `Guild.joined_at`/`unavailable_hidden`, `RawReactionActionEvent.member`, `WebAuthnCredential.rp_id` and `MFAState.backup_codes`
- Added `Guild.voice_states`
- Added `Asset`, the Fluxer Media Proxy image type, with `url`, `key`, `is_animated()`, `with_size()`, `with_format()`, `with_static_format()`, `replace()`, `read()`, `save()` and `to_file()`
- Added Asset properties: `User.avatar`/`default_avatar`/`display_avatar`/`banner`; `GuildMember.avatar`/`default_avatar`/`banner`/`guild_avatar`/`guild_banner`; `Guild` and `PartialGuild` `icon`/`banner`/`splash`/`embed_splash`; `UserProfile.banner`; `GuildMemberProfile.banner`; `Emoji.asset`, `Sticker.asset` and `PartialEmoji.asset`
- Added URL shortcuts: `User.display_avatar_url`, `GuildMember.display_avatar_url`/`guild_banner_url`, `Guild`/`PartialGuild` `banner_url`/`splash_url`/`embed_splash_url`, `GuildMemberProfile.banner_url`, and `url` on `Emoji`, `Sticker` and `PartialEmoji`
- Added `read()`, `save()` and `to_file()` to `Emoji`, `Sticker`, `PartialEmoji` and `Attachment`. Attachments download the URL Fluxer issued, or `proxy_url` with `use_cached=True`

### Changed

- Changed and commented some imports
- The first gateway heartbeat is now sent immediately after Hello instead of after a random delay, so `latency` is available right away

### Breaking

- `GuildMember.display_avatar` is now an `Asset` instead of a URL string. Use `display_avatar.url` or the new `display_avatar_url`
- Image hash fields were renamed to `*_hash` so the plain names can return an `Asset`: `Guild` and `PartialGuild` `icon`/`banner`/`splash`/`embed_splash` → `icon_hash`/`banner_hash`/`splash_hash`/`embed_splash_hash`; `UserProfile.banner` and `GuildMemberProfile.banner` → `banner_hash`; `Webhook.avatar` → `avatar_hash`; `Channel.icon` → `icon_hash`. The `avatar=`/`icon=` parameters of edit and create methods are unchanged
- In guilds, `Message.author`, `ctx.author`, and the user passed to `on_reaction_add` are now the author's `GuildMember` when the payload includes it or the member is cached, and a `User` otherwise. Code checking `isinstance(author, User)` must also accept `GuildMember`
- `Message.member` is now also set when the member comes from the cache, not only from the payload
- `GuildMember` equality and hashing now use the account ID, as `User` does, and a member equals the `User` with the same ID. Members were previously compared field by field and could not be hashed
- Renamed the guild-specific `GuildMember` fields: `avatar_hash` → `guild_avatar_hash`, `banner` → `guild_banner_hash`, `accent_color` → `guild_accent_color`, `mention_flags` → `guild_mention_flags`. The old names now return the account values from `member.user`
- Documented sub-objects are now typed models instead of dicts. Use attribute access (`embed.author.name`, `embed.fields[0].value`) instead of `["key"]`:
  - `Message.embeds`, `MessageSnapshot.embeds` and `WebhookMessage.embeds` are `list[Embed]`. `Embed.author`/`footer`/`image`/`thumbnail`/`video`/`audio`/`provider`/`fields`/`children` are `EmbedAuthor`/`EmbedFooter`/`EmbedMedia`/`EmbedProvider`/`EmbedField`/`Embed`. The `Embed` builder and the payloads it sends are unchanged, and dicts passed to `Embed(...)` are still accepted. A part the embed does not have is an empty, falsy object whose attributes are `None` (`embed.footer.text` is `None`, never an `AttributeError`), so test presence with `if embed.footer:` rather than `is None`
  - `Message.call` is a `MessageCall`, and `mention_channels` is a `list[ChannelMention]`
  - `Invite.guild`, `Invite.channel` and `Invite.inviter` are `PartialGuild`, `PartialInviteChannel` and `User`
  - `AuditLogEntry.options` and `changes` are `AuditLogOptions` and `list[AuditLogChange]` (ID fields as `int`). `AuditLog.users` and `webhooks` are `list[User]` and `list[AuditLogWebhook]`. `AuditLogDiff`/`AuditLogChanges` now alias these types. `AuditLogChange` values stay untyped (passed through as sent), and `has_old_value`/`has_new_value` tell an absent side apart from an explicit `null`
  - `UserProfile.guild_member_profile`, `mutual_guilds` and `connected_accounts` are `GuildMemberProfile`, `list[MutualGuild]` and `list[UserConnection]`
  - `User.pending_bulk_message_deletion` is a `PendingBulkMessageDeletion`

## [0.5.0-alpha.4] (development) - 2026-09-22

### Added

- Added `on_<gateway_event_name>_data` which listens to any gateway event and returns a raw data dict.
- Added `on_reaction_add`
- Added `Member.display_name` and `Member.display_avatar`
- Added `Sticker` as a core import
- Added `message.reference.resolved` to `Message` and `WebhookMessage`
- Added typed wrappers that expose Fluxer’s documented bits for raw model flag integers
- Parse forwarded-message snapshots into `list[MessageSnapshot]` on both `Message` and `WebhookMessage`

### Fixed

- Fixed `AttributeError: 'GuildMember' object has no attribute 'id'`

### Changed

- Improved caching for multiple objects.

### Documentation

- Added new entry
- Updated general lib info.

## [0.5.0-alpha.3] (development) - 2026-09-18

### Added

- Added rework version disclaimer to documentation
- Channel permission handling (read & write)
- Added default help command for fluxer.Bot

### Changed

- Moved documentation-like texts from README.md to the [docs site](https://py.fluxer.how)
- Removed legacy Bot implementation and moved to the new full-featured version

## [0.5.0-alpha.2] (development) - 2026-09-12

### Added, Changed & Fixed

A lot of things, again :)

This update changes basically every file to ensure that all of them follow Python >3.10 practices, code formatting and docstring formatting for future documentation. It also synchronizes the entire codebase to the current (2026-09-11) [Fluxer API documentation](https://docs.fluxer.app) to ensure that we use the right ratelimits and practices.

## [0.5.0-alpha.1] (development) - 2026-09-07

### Added

- New API usage: message search

## [0.5.0] (development) - 2026-09-02

### Added, Changed & Fixed

Initial rework
- Added, changed and fixed a LOT of things.

## [0.4.2] - 2026-03-30

### Added
- Added `escape_mentions` utility method (#73)
- Added subclassed bot example (#72)
- Added basic bot example (#71)
- Added setup hook (#67)
- Added `from_dict` method to Embeds class (#65)
- Added issue templates (#63)
- Added `Client.get_guild` method (#59)
- Added contribution guidelines (#58, #61)
- Added `ban_duration_seconds` parameter to `Guild.ban` (#60)
- Added support for triggering typing indicator in channels (#54)
- Added support for custom prefix handlers for Bot (#53)
- Added message pin and unpin functionality (#46)
- Added support for referenced messages in Message Model (#42)

### Changed
- Standardized embed handling for `message.send` and `channel.send` (#64)
- Improved guild caching and added reply caching (#47)

### Fixed
- Fixed closed sockets being silently dropped (#68)
- Fixed name representation for unicode emojis (#57)
- Fixed commands sorting for cogs (#57)
- Applied checks to development branch
- Fixed ruff format issues

### Documentation
- Improvements for repository contributions (#61)
- Added contributing guidelines (#51, #58)