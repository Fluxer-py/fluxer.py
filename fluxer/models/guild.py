"""The `Guild` model and its cache views, channel creation and moderation calls."""

from __future__ import annotations

from .._model_factory import _snapshot

from ..asset import _GuildImages

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from collections.abc import Mapping, Sequence
from .._collections import _EntitySequence

from .channel import Channel
from .forum import EmojiInput, ForumTag, _emoji_fields
from .emoji import Emoji
from .member import GuildMember
from .role import Role
from .thread import ThreadArchiveDuration, ThreadMember
from ..enums import ChannelType, ForumLayoutType, ForumOrderType
from ..permissions import PermissionOverwrite
from ..audit_logs import AuditLog
from ..invite import Invite
from ..sticker import Sticker

from ..utils import snowflake_to_datetime
from ..fluxer_models import (
    BulkEmojiResult,
    BulkStickerResult,
    DiscoveryApplication,
    DiscoveryStatus,
    GuildTransferResult,
    SearchAuthorType,
    SearchContentType,
    SearchEmbedType,
    SearchResponse,
    SearchSortBy,
    SearchSortOrder,
    VanityUrl,
    parse_search_response,
)

if TYPE_CHECKING:
    from ..abc import Snowflake
    from ..state import ConnectionState
    from ..http import HTTPClient
    from .voice import VoiceState


def _overwrite_payloads(
    overwrites: Mapping[Any, PermissionOverwrite],
) -> list[dict[str, Any]]:
    """Turn a target-to-overwrite mapping into channel-create overwrite payloads."""
    payloads = []
    for target, overwrite in overwrites.items():
        allow, deny = overwrite.pair()
        payloads.append(
            {
                "id": str(target.id),
                "type": 0 if isinstance(target, Role) else 1,
                "allow": str(int(allow)),
                "deny": str(int(deny)),
            }
        )
    return payloads


@dataclass(slots=True)
class Guild(_GuildImages):
    """A Fluxer guild (a server or community).

    You get guilds from `Client.guilds`, `Client.get_guild()`,
    `Client.fetch_guild()` and `Message.guild`; don't create them yourself.
    The cached collections (`roles`, `channels`, `members`, `emojis`,
    `stickers`, `threads`) are read-only views kept up to date by gateway
    events; use the `get_*` methods for lookups by ID and the `fetch_*`
    methods to ask the API. `str(guild)` returns the guild name.

    Image fields hold hashes; the `icon`, `banner`, `splash` and
    `embed_splash` properties (and their `*_url` forms) turn them into
    [Asset][fluxer.Asset] objects.

    Attributes:
        id: The guild ID.
        name: The guild name (1 to 100 characters), or `None` for an
            unavailable guild.
        icon_hash: The guild icon hash, or `None` when there is no icon.
        owner_id: The ID of the guild owner, or `None` if not included.
        member_count: The number of members, as sent with the full guild
            payload, or `None` if not included.
        unavailable: Whether the guild is unavailable because of an outage.
            An unavailable guild has only `id` filled in.
        unavailable_hidden: Whether an unavailable guild is hidden from the
            client.
        joined_at: When the current account joined the guild, as an
            ISO 8601 string, or `None` if not included or not a member.
        roles: The cached roles, as a read-only sequence.
        channels: The cached channels you can view, without threads, as a
            read-only sequence.
        members: The cached members, as a read-only sequence. Usually only
            part of the guild; see `member_cache_complete`.
        emojis: The cached custom emojis, as a read-only sequence.
        stickers: The cached stickers, as a read-only sequence.
        threads: The cached active threads you can view, as a read-only
            sequence. Archived threads leave the cache.
        banner_hash: The guild banner hash, or `None`. Also `None` when the
            guild lacks the `BANNER` feature.
        splash_hash: The invite splash hash, or `None`. Also `None` when the
            guild lacks the `INVITE_SPLASH` feature.
        embed_splash_hash: The embedded invite splash hash, or `None`.
        vanity_url_code: The custom invite code, or `None` when none is set.
        message_history_cutoff: The earliest message a member without
            `READ_MESSAGE_HISTORY` can see, as an ISO 8601 string, or `None`
            when such members can't see any earlier messages.
        content_warning_text: The content warning text (at most 200
            characters), or `None` for the default text.
        banner_width: The banner width in pixels, or `None` without a banner.
        banner_height: The banner height in pixels, or `None` without a
            banner.
        splash_width: The invite splash width in pixels, or `None`.
        splash_height: The invite splash height in pixels, or `None`.
        embed_splash_width: The embedded invite splash width in pixels, or
            `None`.
        embed_splash_height: The embedded invite splash height in pixels, or
            `None`.
        online_count: The number of online members, or `None` if not
            included.
        approximate_member_count: The approximate member count. Only filled
            by the current-user guild list when counts are requested;
            otherwise `None`.
        approximate_presence_count: The approximate online member count.
            Only filled like `approximate_member_count`; otherwise `None`.
        splash_card_alignment: The splash card alignment, as a number.
        system_channel_flags: The system channel flags, as an integer bit
            mask.
        afk_timeout: How long a member must be inactive in voice before
            being moved to the AFK channel, in seconds (60 to 3600).
        verification_level: The verification level, as a number.
        mfa_level: The MFA level required for moderation actions, as a
            number.
        nsfw_level: The NSFW level, as a number.
        content_warning_level: The content warning level, as a number.
        explicit_content_filter: The explicit content filter level, as a
            number.
        default_message_notifications: The default message notification
            level, as a number.
        disabled_operations: The disabled guild operations, as an integer bit
            mask.
        system_channel_id: The ID of the text or announcement channel that
            gets system messages, or `None`.
        rules_channel_id: The ID of the rules channel, or `None`.
        afk_channel_id: The ID of the voice channel inactive members are
            moved to, or `None`.
        permissions: Your permissions in the guild as an integer bit mask.
            Only filled by the current-user guild list; otherwise `None`.
        nsfw: Whether the guild is marked as adult content.
        features: The guild feature names, such as ``"VANITY_URL"``, in no
            fixed order.
    """

    id: int
    name: str | None = None
    icon_hash: str | None = None
    owner_id: int | None = None
    member_count: int | None = None
    unavailable: bool = False
    unavailable_hidden: bool = False
    joined_at: str | None = None
    roles: Sequence[Role] = field(default_factory=list)
    channels: Sequence[Channel] = field(default_factory=list)
    members: Sequence[GuildMember] = field(default_factory=list)
    emojis: Sequence[Emoji] = field(default_factory=list)
    stickers: Sequence[Sticker] = field(default_factory=list)
    threads: Sequence[Channel] = field(default_factory=list)
    _member_cache_complete: bool = field(default=False, repr=False)

    banner_hash: str | None = None
    splash_hash: str | None = None
    embed_splash_hash: str | None = None
    vanity_url_code: str | None = None
    message_history_cutoff: str | None = None
    content_warning_text: str | None = None
    banner_width: int | None = None
    banner_height: int | None = None
    splash_width: int | None = None
    splash_height: int | None = None
    embed_splash_width: int | None = None
    embed_splash_height: int | None = None
    online_count: int | None = None
    approximate_member_count: int | None = None
    approximate_presence_count: int | None = None
    splash_card_alignment: int = 0
    system_channel_flags: int = 0
    afk_timeout: int = 0
    verification_level: int = 0
    mfa_level: int = 0
    nsfw_level: int = 0
    content_warning_level: int = 0
    explicit_content_filter: int = 0
    default_message_notifications: int = 0
    disabled_operations: int = 0
    system_channel_id: int | None = None
    rules_channel_id: int | None = None
    afk_channel_id: int | None = None
    permissions: int | None = None
    nsfw: bool = False
    features: list[str] = field(default_factory=list)

    _state: ConnectionState | None = field(default=None, repr=False, compare=False)
    _http: HTTPClient | None = field(default=None, repr=False)

    def __setattr__(self, name: str, value: Any) -> None:
        """Wrap the cached collections in read-only views and block reassigning them."""
        if name in ("roles", "channels", "members", "emojis", "stickers", "threads"):
            if hasattr(self, name):
                raise AttributeError(f"Guild.{name} is a read-only cache view")
            value = _EntitySequence(value)
        object.__setattr__(self, name, value)

    @property
    def _roles(self) -> dict[int, Role]:
        return cast(_EntitySequence[Role], self.roles)._data

    @property
    def _channels(self) -> dict[int, Channel]:
        return cast("_EntitySequence[Channel]", self.channels)._data

    @property
    def _members(self) -> dict[int, GuildMember]:
        return cast(_EntitySequence[GuildMember], self.members)._data

    @property
    def _emojis(self) -> dict[int, Emoji]:
        return cast(_EntitySequence[Emoji], self.emojis)._data

    @property
    def _stickers(self) -> dict[int, Sticker]:
        return cast(_EntitySequence[Sticker], self.stickers)._data

    @property
    def _threads(self) -> dict[int, Channel]:
        return cast("_EntitySequence[Channel]", self.threads)._data

    @property
    def member_cache_complete(self) -> bool:
        """Whether the cached `members` hold the guild's full roster.

        `False` for the initial guild snapshot, after partial member requests,
        and when member caching is turned off.
        """
        return self._member_cache_complete

    @property
    def shard_id(self) -> int:
        """The gateway shard that receives this guild's events.

        Computed as ``(guild_id >> 22) % shard_count``; `0` when the client isn't
        sharded.
        """
        count = self._state.shard_count if self._state is not None else None
        if not count:
            return 0
        return (self.id >> 22) % count

    @property
    def voice_states(self) -> list[VoiceState]:
        """The cached voice states in this guild's channels you can view.

        Empty when the guild isn't attached to a live client cache.
        """
        if self._state is None:
            return []
        return list(self._state.voice_states.get(self.id, {}).values())

    def get_member(self, user_id: int) -> GuildMember | None:
        """Get a cached member by user ID.

        No request is made. The member cache is usually incomplete; use
        `fetch_member()` when this returns `None`.

        Args:
            user_id: The member's user ID.

        Returns:
            The member, or `None` if it isn't cached.
        """
        return self._members.get(user_id)

    def get_channel(self, channel_id: int) -> Channel | None:
        """Get a cached channel by ID. Threads are not included.

        Args:
            channel_id: The channel ID.

        Returns:
            The channel, or `None` if it isn't cached.
        """
        return self._channels.get(channel_id)

    def get_thread(self, thread_id: int) -> Channel | None:
        """Get a cached active thread by ID.

        Args:
            thread_id: The thread ID.

        Returns:
            The thread, or `None` if it isn't cached.
        """
        return self._threads.get(thread_id)

    def get_channel_or_thread(self, channel_id: int) -> Channel | None:
        """Get a cached channel or active thread by ID.

        Args:
            channel_id: The channel or thread ID.

        Returns:
            The channel or thread, or `None` if neither is cached.
        """
        return self._channels.get(channel_id) or self._threads.get(channel_id)

    def get_role(self, role_id: int) -> Role | None:
        """Get a cached role by ID.

        Args:
            role_id: The role ID.

        Returns:
            The role, or `None` if it isn't cached.
        """
        return self._roles.get(role_id)

    @property
    def default_role(self) -> Role | None:
        """The guild's `@everyone` role, which has the guild's ID.

        `None` when the roles aren't cached.
        """
        return self._roles.get(self.id)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> Guild:
        """Build a guild from a Fluxer guild payload.

        Args:
            data: The guild payload, as sent by the API or in a Guild Create
                event.
            http: The HTTP client used for API calls on the guild, or `None`.

        Returns:
            The parsed guild.
        """
        data = {**data.get("properties", {}), **data}
        guild_id = int(data["id"])
        guild = cls(
            id=int(data["id"]),
            name=data.get("name"),
            icon_hash=data.get("icon"),
            owner_id=int(data["owner_id"]) if data.get("owner_id") else None,
            member_count=data.get("member_count"),
            unavailable=data.get("unavailable", False),
            unavailable_hidden=data.get("unavailable_hidden", False),
            joined_at=data.get("joined_at"),
            roles=[
                Role.from_data(role, http, guild_id) for role in data.get("roles", [])
            ],
            channels=[
                Channel.from_data({**channel, "guild_id": str(guild_id)}, http)
                for channel in data.get("channels", [])
            ],
            members=[
                GuildMember.from_data(member, http, guild_id=guild_id)
                for member in data.get("members", [])
            ],
            emojis=[
                Emoji.from_data(emoji, http, guild_id=guild_id)
                for emoji in data.get("emojis", [])
            ],
            stickers=[
                Sticker.from_data(sticker, http, guild_id=guild_id)
                for sticker in data.get("stickers", [])
            ],
            threads=[
                Channel.from_data({**thread, "guild_id": str(guild_id)}, http)
                for thread in data.get("threads", [])
            ],
            banner_hash=data.get("banner", None),
            splash_hash=data.get("splash", None),
            embed_splash_hash=data.get("embed_splash", None),
            vanity_url_code=data.get("vanity_url_code", None),
            message_history_cutoff=data.get("message_history_cutoff", None),
            content_warning_text=data.get("content_warning_text", None),
            banner_width=data.get("banner_width", None),
            banner_height=data.get("banner_height", None),
            splash_width=data.get("splash_width", None),
            splash_height=data.get("splash_height", None),
            embed_splash_width=data.get("embed_splash_width", None),
            embed_splash_height=data.get("embed_splash_height", None),
            online_count=data.get("online_count", None),
            approximate_member_count=data.get("approximate_member_count", None),
            approximate_presence_count=data.get("approximate_presence_count", None),
            splash_card_alignment=data.get("splash_card_alignment", 0),
            system_channel_flags=data.get("system_channel_flags", 0),
            afk_timeout=data.get("afk_timeout", 0),
            verification_level=data.get("verification_level", 0),
            mfa_level=data.get("mfa_level", 0),
            nsfw_level=data.get("nsfw_level", 0),
            content_warning_level=data.get("content_warning_level", 0),
            explicit_content_filter=data.get("explicit_content_filter", 0),
            default_message_notifications=data.get("default_message_notifications", 0),
            disabled_operations=data.get("disabled_operations", 0),
            system_channel_id=int(data["system_channel_id"])
            if data.get("system_channel_id") is not None
            else None,
            rules_channel_id=int(data["rules_channel_id"])
            if data.get("rules_channel_id") is not None
            else None,
            afk_channel_id=int(data["afk_channel_id"])
            if data.get("afk_channel_id") is not None
            else None,
            permissions=int(data["permissions"])
            if data.get("permissions") is not None
            else None,
            nsfw=data.get("nsfw", False),
            features=list(data.get("features", [])),
            _http=http,
            _state=getattr(http, "_state", None),
        )

        for channel in guild.channels:
            channel._guild = guild
        for thread in guild.threads:
            thread._guild = guild
        return guild

    @property
    def created_at(self) -> datetime:
        """When the guild was created, in UTC, derived from its ID."""
        return snowflake_to_datetime(self.id)

    async def fetch_emojis(self) -> list[Emoji]:
        """Fetch all custom emojis in this guild from the API.

        Returns:
            The guild's emojis.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            NotFound: The guild doesn't exist or you aren't in it.
            HTTPException: Fetching the emojis failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch emojis without HTTPClient")

        data = await self._http.get_guild_emojis(self.id)
        # Pass guild_id when creating emojis since API doesn't always return it
        return [
            _snapshot(Emoji.from_data, emoji_data, self._http, guild_id=self.id)
            for emoji_data in data
        ]

    async def active_threads(self) -> list[Channel]:
        """Fetch every active thread in this guild that you can view.

        Bots only. The result is not added to the cache, like the equivalent.

        Returns:
            The active threads, newest first. `Channel.me` is set on the threads
            you have joined.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You can't list threads, for example because you aren't a
                bot.
            HTTPException: Fetching the threads failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch threads without HTTPClient")
        data = await self._http.get_active_threads(self.id)
        members = {
            int(item["id"]): item
            for item in data.get("members", [])
            if item.get("id") is not None
        }
        user = self._state.user if self._state is not None else None
        threads = []
        for item in data.get("threads", []):
            thread = _snapshot(
                Channel.from_data, {**item, "guild_id": str(self.id)}, self._http
            )
            thread._guild = self
            own = members.get(thread.id)
            if own is not None and (own.get("user_id") or user is not None):
                thread._me = ThreadMember.from_data(
                    own,
                    thread_id=thread.id,
                    user_id=user.id if user is not None else None,
                    guild_id=self.id,
                    state=self._state,
                )
            threads.append(thread)
        return threads

    # -- Role Management Methods --
    async def fetch_roles(self) -> list[Role]:
        """Fetch all roles in this guild from the API.

        Returns:
            The guild's roles, including `@everyone`.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            NotFound: The guild doesn't exist or you aren't in it.
            HTTPException: Fetching the roles failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch roles without HTTPClient")

        data = await self._http.get_guild_roles(self.id)
        return [
            _snapshot(Role.from_data, role_data, self._http, guild_id=self.id)
            for role_data in data
        ]

    async def _create_channel(
        self,
        channel_type: ChannelType,
        name: str,
        *,
        category: Snowflake | int | None,
        overwrites: Mapping[Any, PermissionOverwrite] | None,
        reason: str | None,
        nsfw: bool | None = None,
        **fields: Any,
    ) -> Channel:
        if not self._http:
            raise RuntimeError("Cannot create a channel without HTTPClient")
        payload = {key: value for key, value in fields.items() if value is not None}
        if overwrites is not None:
            payload["permission_overwrites"] = _overwrite_payloads(overwrites)
        data = await self._http.create_guild_channel(
            self.id,
            name=name,
            type=int(channel_type),
            parent_id=(category if isinstance(category, int) else category.id)
            if category is not None
            else None,
            nsfw=bool(nsfw),
            reason=reason,
            **payload,
        )
        channel = _snapshot(Channel.from_data, data, self._http)
        channel._guild = self
        return channel

    async def create_text_channel(
        self,
        name: str,
        *,
        reason: str | None = None,
        category: Snowflake | int | None = None,
        news: bool = False,
        topic: str | None = None,
        slowmode_delay: int | None = None,
        nsfw: bool | None = None,
        overwrites: Mapping[Any, PermissionOverwrite] | None = None,
        default_auto_archive_duration: ThreadArchiveDuration | None = None,
        default_thread_slowmode_delay: int | None = None,
    ) -> Channel:
        """Create a text channel, or an announcement channel with `news=True`.

        You need the `MANAGE_CHANNELS` permission.

        Args:
            name: The channel name. Fluxer lowercases text channel names and
                turns spaces into hyphens unless the guild allows flexible names.
            reason: The reason shown in the audit log.
            category: The parent category, or its ID.
            news: Whether to create an announcement channel.
            topic: The channel topic, 1 to 1024 characters.
            slowmode_delay: The slowmode delay in seconds (0 to 21600).
            nsfw: Whether the channel is age-restricted. By default it inherits.
            overwrites: Permission overwrites keyed by role or member. Without
                them, a channel in a category copies the category's overwrites.
            default_auto_archive_duration: The stored default archive duration
                for threads. Fluxer does not apply it to new threads.
            default_thread_slowmode_delay: The slowmode delay new threads get, in
                seconds.

        Returns:
            The created channel.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create channels.
            HTTPException: Creating the channel failed.
        """
        return await self._create_channel(
            ChannelType.GUILD_ANNOUNCEMENT if news else ChannelType.GUILD_TEXT,
            name,
            category=category,
            overwrites=overwrites,
            reason=reason,
            nsfw=nsfw,
            topic=topic,
            rate_limit_per_user=slowmode_delay,
            default_auto_archive_duration=default_auto_archive_duration,
            default_thread_rate_limit_per_user=default_thread_slowmode_delay,
        )

    async def create_announcement_channel(
        self,
        name: str,
        *,
        reason: str | None = None,
        category: Snowflake | int | None = None,
        topic: str | None = None,
        slowmode_delay: int | None = None,
        nsfw: bool | None = None,
        overwrites: Mapping[Any, PermissionOverwrite] | None = None,
    ) -> Channel:
        """Create an announcement channel.

        Same as `create_text_channel(news=True)`. You need the
        `MANAGE_CHANNELS` permission.

        Args:
            name: The channel name.
            reason: The reason shown in the audit log.
            category: The parent category, or its ID.
            topic: The channel topic, 1 to 1024 characters.
            slowmode_delay: The slowmode delay in seconds (0 to 21600).
            nsfw: Whether the channel is age-restricted. By default it inherits.
            overwrites: Permission overwrites keyed by role or member.

        Returns:
            The created channel.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create channels.
            HTTPException: Creating the channel failed.
        """
        return await self.create_text_channel(
            name,
            reason=reason,
            category=category,
            news=True,
            topic=topic,
            slowmode_delay=slowmode_delay,
            nsfw=nsfw,
            overwrites=overwrites,
        )

    async def create_voice_channel(
        self,
        name: str,
        *,
        reason: str | None = None,
        category: Snowflake | int | None = None,
        bitrate: int | None = None,
        user_limit: int | None = None,
        rtc_region: str | None = None,
        overwrites: Mapping[Any, PermissionOverwrite] | None = None,
        nsfw: bool | None = None,
    ) -> Channel:
        """Create a voice channel.

        You need the `MANAGE_CHANNELS` permission.

        Args:
            name: The channel name.
            reason: The reason shown in the audit log.
            category: The parent category, or its ID.
            bitrate: The bitrate in bits per second (8000 to 384000, default
                64000).
            user_limit: The most members allowed at once, 0 to 99 (0 for no
                limit).
            rtc_region: The voice region ID. By default the region is automatic.
            overwrites: Permission overwrites keyed by role or member.
            nsfw: Whether the channel is age-restricted. By default it inherits.

        Returns:
            The created channel.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create channels.
            HTTPException: Creating the channel failed.
        """
        return await self._create_channel(
            ChannelType.GUILD_VOICE,
            name,
            category=category,
            overwrites=overwrites,
            reason=reason,
            nsfw=nsfw,
            bitrate=bitrate,
            user_limit=user_limit,
            rtc_region=rtc_region,
        )

    async def create_category(
        self,
        name: str,
        *,
        overwrites: Mapping[Any, PermissionOverwrite] | None = None,
        reason: str | None = None,
    ) -> Channel:
        """Create a category. `create_category_channel()` is an alias.

        You need the `MANAGE_CHANNELS` permission.

        Args:
            name: The category name.
            overwrites: Permission overwrites keyed by role or member.
            reason: The reason shown in the audit log.

        Returns:
            The created category.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create channels.
            HTTPException: Creating the category failed.
        """
        return await self._create_channel(
            ChannelType.GUILD_CATEGORY,
            name,
            category=None,
            overwrites=overwrites,
            reason=reason,
        )

    create_category_channel = create_category

    async def create_forum(
        self,
        name: str,
        *,
        topic: str | None = None,
        category: Snowflake | int | None = None,
        slowmode_delay: int | None = None,
        nsfw: bool | None = None,
        media: bool = False,
        overwrites: Mapping[Any, PermissionOverwrite] | None = None,
        reason: str | None = None,
        default_auto_archive_duration: ThreadArchiveDuration | None = None,
        default_thread_slowmode_delay: int | None = None,
        default_sort_order: ForumOrderType | None = None,
        default_reaction_emoji: EmojiInput | None = None,
        default_layout: ForumLayoutType | None = None,
        available_tags: Sequence[ForumTag] | None = None,
    ) -> Channel:
        """Create a forum channel, or a media channel with `media=True`.

        You need the `MANAGE_CHANNELS` permission.

        Args:
            name: The channel name.
            topic: The posting guidelines, 1 to 4096 characters.
            category: The parent category, or its ID.
            slowmode_delay: How long a member waits between new posts, in
                seconds.
            nsfw: Whether the channel is age-restricted. By default it inherits.
            media: Whether to create a media channel.
            overwrites: Permission overwrites keyed by role or member.
            reason: The reason shown in the audit log.
            default_auto_archive_duration: The stored default archive duration.
                Fluxer does not apply it to new posts.
            default_thread_slowmode_delay: The slowmode delay new posts get, in
                seconds.
            default_sort_order: The default post sort order.
            default_reaction_emoji: The reaction shown on each post.
            default_layout: The default post layout. Ignored for media channels.
            available_tags: The tags posts can apply, at most 20.

        Returns:
            The created channel.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create channels.
            HTTPException: Creating the channel failed.
        """
        return await self._create_channel(
            ChannelType.GUILD_MEDIA if media else ChannelType.GUILD_FORUM,
            name,
            category=category,
            overwrites=overwrites,
            reason=reason,
            nsfw=nsfw,
            topic=topic,
            rate_limit_per_user=slowmode_delay,
            default_auto_archive_duration=default_auto_archive_duration,
            default_thread_rate_limit_per_user=default_thread_slowmode_delay,
            default_sort_order=int(default_sort_order)
            if default_sort_order is not None
            else None,
            default_reaction_emoji=_emoji_fields(default_reaction_emoji)
            if default_reaction_emoji is not None
            else None,
            default_forum_layout=int(default_layout)
            if default_layout is not None and not media
            else None,
            available_tags=[tag.to_dict() for tag in available_tags]
            if available_tags is not None
            else None,
        )

    async def create_link_channel(
        self,
        name: str,
        *,
        url: str,
        category: Snowflake | int | None = None,
        overwrites: Mapping[Any, PermissionOverwrite] | None = None,
        reason: str | None = None,
    ) -> Channel:
        """Create a link channel, whose only content is an external URL.

        You need the `MANAGE_CHANNELS` permission.

        Args:
            name: The channel name.
            url: The ``http`` or ``https`` destination, at most 2048 characters.
            category: The parent category, or its ID.
            overwrites: Permission overwrites keyed by role or member.
            reason: The reason shown in the audit log.

        Returns:
            The created channel.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create channels.
            HTTPException: Creating the channel failed.
        """
        return await self._create_channel(
            ChannelType.GUILD_LINK,
            name,
            category=category,
            overwrites=overwrites,
            reason=reason,
            url=url,
        )

    async def create_role(
        self,
        *,
        name: str | None = None,
        permissions: int | None = None,
        color: int = 0,
        hoist: bool = False,
        mentionable: bool = False,
    ) -> Role:
        """Create a role in this guild.

        You need the `MANAGE_ROLES` permission. Fluxer creates the role at
        position 1, just above `@everyone`.

        Args:
            name: The role name, or `None` for Fluxer's default name.
            permissions: The permission bit mask, or `None` for Fluxer's default.
            color: The role colour as an RGB integer.
            hoist: Whether the role's members show as their own group.
            mentionable: Whether members can mention the role.

        Returns:
            The created role.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to create roles.
            HTTPException: Creating the role failed.
        """
        if not self._http:
            raise RuntimeError("Cannot create role without HTTPClient")

        data = await self._http.create_guild_role(
            self.id,
            name=name,
            permissions=permissions,
            color=color,
            hoist=hoist,
            mentionable=mentionable,
        )
        return _snapshot(Role.from_data, data, self._http, guild_id=self.id)

    # -- Member Management Methods --
    async def fetch_member(self, user_id: int) -> GuildMember:
        """Fetch a member of this guild from the API.

        Args:
            user_id: The member's user ID.

        Returns:
            The member.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            NotFound: The user isn't a member of the guild.
            HTTPException: Fetching the member failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch member without HTTPClient")

        data = await self._http.get_guild_member(self.id, user_id)
        return _snapshot(GuildMember.from_data, data, self._http, guild_id=self.id)

    async def fetch_members(
        self, *, limit: int = 100, after: int | None = None
    ) -> list[GuildMember]:
        """Fetch one page of members from the API, in ascending user ID order.

        To page through the whole guild, pass the last returned member's ID as
        `after` in the next call.

        Args:
            limit: The maximum number of members to return (1 to 1000).
            after: Only return members whose user ID is greater than this.

        Returns:
            The members on this page.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            HTTPException: Fetching the members failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch members without HTTPClient")

        data = await self._http.get_guild_members(self.id, limit=limit, after=after)
        return [
            _snapshot(GuildMember.from_data, member_data, self._http, guild_id=self.id)
            for member_data in data
        ]

    # -- Moderation Methods --
    async def kick(self, user_id: int, *, reason: str | None = None) -> None:
        """Remove a member from this guild.

        You need the `KICK_MEMBERS` permission and a higher role than the member.

        Args:
            user_id: The ID of the member to kick.
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to kick this member.
            NotFound: The user isn't a member, or is you or the owner.
            HTTPException: Kicking the member failed.
        """
        if not self._http:
            raise RuntimeError("Cannot kick member without HTTPClient")

        await self._http.kick_guild_member(self.id, user_id, reason=reason)

    async def ban(
        self,
        user_id: int,
        *,
        ban_duration_seconds: int = 0,
        delete_message_days: int = 0,
        delete_message_seconds: int = 0,
        reason: str | None = None,
    ) -> None:
        """Ban a user from this guild.

        You need the `BAN_MEMBERS` permission. The user doesn't have to be a
        member; if they are, your highest role must be above theirs. Banning a
        user who is already banned replaces the ban.

        Args:
            user_id: The ID of the user to ban.
            ban_duration_seconds: How long the ban lasts, in seconds (60 to
                63072000), or `0` for a permanent ban.
            delete_message_days: How many days of the user's guild messages to
                delete (0 to 7). Ignored by Fluxer when `delete_message_seconds`
                is set.
            delete_message_seconds: How many seconds of the user's guild
                messages to delete (0 to 604800).
            reason: The reason shown in the audit log and stored on the ban.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to ban this user.
            NotFound: The user doesn't exist, or is you.
            HTTPException: Banning the user failed, for example because a value
                is out of range.
        """
        if not self._http:
            raise RuntimeError("Cannot ban member without HTTPClient")

        await self._http.ban_guild_member(
            self.id,
            user_id,
            ban_duration_seconds=ban_duration_seconds,
            delete_message_days=delete_message_days,
            delete_message_seconds=delete_message_seconds,
            reason=reason,
        )

    async def unban(self, user_id: int, *, reason: str | None = None) -> None:
        """Remove a user's ban from this guild.

        You need the `BAN_MEMBERS` permission. The user can then rejoin through
        an invite; messages deleted by the ban stay deleted.

        Args:
            user_id: The ID of the banned user.
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to unban users.
            NotFound: The user isn't banned.
            HTTPException: Removing the ban failed.
        """
        if not self._http:
            raise RuntimeError("Cannot unban user without HTTPClient")

        await self._http.unban_guild_member(self.id, user_id, reason=reason)

    async def invites(self) -> list[Invite]:
        """Fetch every invite in this guild, newest first.

        You need the `MANAGE_GUILD` permission.

        Returns:
            The guild's invites.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to list invites.
            HTTPException: Fetching the invites failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch invites without HTTPClient")
        data = await self._http.get_guild_invites(self.id)
        return [Invite.from_data(item, self._http) for item in data]

    async def audit_logs(self, **kwargs: Any) -> AuditLog:
        """Fetch one page of this guild's audit log, newest first.

        You need the `VIEW_AUDIT_LOG` permission.

        Args:
            **kwargs: Query filters sent as-is: `limit` (0 to 100, default 50),
                `before` or `after` (an entry ID; not both), `user_id` (only
                entries made by this user) and `action_type` (an audit action
                number).

        Returns:
            The audit log page, with its entries and the users, webhooks and
            other objects they reference.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to view the audit log.
            HTTPException: Fetching the audit log failed, for example because
                both `before` and `after` were given.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch audit logs without HTTPClient")
        data = await self._http.get_guild_audit_logs(self.id, **kwargs)
        return _snapshot(AuditLog.from_data, data, self._http)

    async def fetch_stickers(self) -> list[Sticker]:
        """Fetch all stickers in this guild from the API.

        Returns:
            The guild's stickers.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            NotFound: The guild doesn't exist or you aren't in it.
            HTTPException: Fetching the stickers failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch stickers without HTTPClient")
        data = await self._http.get_guild_stickers(self.id)
        return [
            _snapshot(Sticker.from_data, item, self._http, guild_id=self.id)
            for item in data
        ]

    async def discovery_status(self) -> DiscoveryStatus:
        """Fetch this guild's discovery listing status.

        Works for guilds that have never applied too. You need the
        `MANAGE_GUILD` permission.

        Returns:
            The guild's discovery application status.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to manage the guild.
            HTTPException: Fetching the status failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch discovery status without HTTPClient")
        return DiscoveryStatus.from_data(
            await self._http.get_guild_discovery_status(self.id), self._http
        )

    async def apply_for_discovery(self, **payload: Any) -> DiscoveryApplication:
        """Apply to list this guild in discovery.

        You need the `MANAGE_GUILD` permission. The application stays pending
        until an instance admin reviews it, unless the guild is verified or
        partnered, in which case it is approved right away.

        Args:
            **payload: The application fields sent as the JSON body:
                `description` (10 to 300 characters, required), `category_type`
                (a discovery category number, required), `primary_language`
                (default ``"en-US"``) and `custom_tags` (at most 10).

        Returns:
            The submitted application.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission, or the description is blocked.
            HTTPException: Applying failed, for example because the guild has
                too few members or already applied.
        """
        if not self._http:
            raise RuntimeError("Cannot apply for discovery without HTTPClient")
        method = getattr(self._http, "apply_for_guild_discovery", None)
        if method is None:
            method = self._http.apply_for_discovery
        return DiscoveryApplication.from_data(
            await method(self.id, **payload), self._http
        )

    async def edit_discovery_application(self, **payload: Any) -> DiscoveryApplication:
        """Edit this guild's pending or approved discovery application.

        You need the `MANAGE_GUILD` permission. The application status doesn't
        change.

        Args:
            **payload: The fields to change, sent as the JSON body:
                `description`, `category_type`, `primary_language` and
                `custom_tags` (the full new list).

        Returns:
            The updated application.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission, or the description is blocked.
            NotFound: The guild has no application.
            HTTPException: Editing failed, for example because the application
                was already rejected or removed.
        """
        if not self._http:
            raise RuntimeError("Cannot edit discovery application without HTTPClient")
        method = getattr(self._http, "edit_guild_discovery_application", None)
        if method is None:
            method = self._http.edit_discovery_application
        return DiscoveryApplication.from_data(
            await method(self.id, **payload),
            self._http,
        )

    async def withdraw_discovery_application(self) -> None:
        """Withdraw this guild's discovery application.

        You need the `MANAGE_GUILD` permission. Withdrawing an approved listing
        removes the guild from discovery search.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to manage the guild.
            NotFound: The guild has no application.
            HTTPException: Withdrawing failed.
        """
        if not self._http:
            raise RuntimeError(
                "Cannot withdraw discovery application without HTTPClient"
            )
        await self._http.withdraw_discovery_application(self.id)

    async def join_discovery(self) -> None:
        """Join this guild through discovery, without an invite.

        The guild needs an approved discovery listing and invites turned on.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: Invites are off, you are banned, or your account is
                limited.
            HTTPException: Joining failed, for example because the guild isn't
                listed or is full.

        Note:
            Fluxer documents this route for user accounts; it is not marked as
            available to bots.
        """
        if not self._http:
            raise RuntimeError("Cannot join discovery guild without HTTPClient")
        return await self._http.join_discovery_guild(self.id)

    async def get_vanity_url(self) -> VanityUrl:
        """Fetch this guild's custom invite URL.

        You need the `MANAGE_GUILD` permission.

        Returns:
            The custom invite code and its use count.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to manage the guild.
            HTTPException: Fetching the custom invite URL failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch vanity URL without HTTPClient")
        return VanityUrl.from_data(
            await self._http.get_guild_vanity_url(self.id), self._http
        )

    async def update_vanity_url(self, code: str) -> VanityUrl:
        """Set this guild's custom invite code.

        You need the `MANAGE_GUILD` permission, and the guild needs the
        `VANITY_URL` feature.

        Args:
            code: The new code. Fluxer lowercases it and turns spaces into
                hyphens; it must be 2 to 32 characters of `a-z`, `0-9` and inner
                hyphens, and can't contain ``fluxer``.

        Returns:
            The custom invite code as Fluxer stored it.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission to manage the guild.
            HTTPException: Setting the code failed, for example because another
                invite already uses it.
        """
        if not self._http:
            raise RuntimeError("Cannot update vanity URL without HTTPClient")
        return VanityUrl.from_data(
            await self._http.update_guild_vanity_url(self.id, code), self._http
        )

    async def transfer_ownership(
        self, new_owner_id: int | str, **payload: Any
    ) -> GuildTransferResult:
        """Make another member the owner of this guild.

        Only the current owner can do this. A bot owner needs no extra
        verification; a user owner must pass sudo verification fields in
        `payload`. The previous owner keeps their roles.

        Args:
            new_owner_id: The ID of the member to make the owner. It can't be a
                bot.
            **payload: Extra JSON body fields for sudo verification, such as
                `password`, `mfa_method` and `mfa_code`.

        Returns:
            The guild ID and its new owner ID.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You aren't the owner, or verification is required.
            HTTPException: Transferring failed, for example because the
                password or code was wrong.
        """
        if not self._http:
            raise RuntimeError("Cannot transfer ownership without HTTPClient")
        return GuildTransferResult.from_data(
            await self._http.transfer_guild_ownership(self.id, new_owner_id, **payload),
            self._http,
        )

    async def bulk_create_emojis(self, emojis: list[dict[str, Any]]) -> BulkEmojiResult:
        """Create up to 50 emojis in one request.

        You need the `CREATE_EXPRESSIONS` permission. Items that fail (for
        example because the guild is full) are reported in the result while the
        rest are still created.

        Args:
            emojis: The emojis to create, each a dict with `name` (2 to 32
                ASCII letters, digits and underscores) and `image` (base64 image
                data).

        Returns:
            The created emojis and the items that failed.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission, or a name is blocked.
            HTTPException: The request failed, for example because the list is
                empty or longer than 50.
        """
        if not self._http:
            raise RuntimeError("Cannot create emojis without HTTPClient")
        return BulkEmojiResult.from_data(
            await self._http.bulk_create_guild_emojis(self.id, emojis), self._http
        )

    async def bulk_create_stickers(
        self, stickers: list[dict[str, Any]]
    ) -> BulkStickerResult:
        """Create up to 50 stickers in one request.

        You need the `CREATE_EXPRESSIONS` permission. Items that fail are
        reported in the result while the rest are still created.

        Args:
            stickers: The stickers to create, each a dict with `name` (2 to 30
                characters), `image` (base64 image data) and optionally
                `description` (1 to 500 characters) and `tags` (at most 10).

        Returns:
            The created stickers and the items that failed.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: You lack the permission, or a name is blocked.
            HTTPException: The request failed, for example because the list is
                empty or longer than 50.
        """
        if not self._http:
            raise RuntimeError("Cannot create stickers without HTTPClient")
        return BulkStickerResult.from_data(
            await self._http.bulk_create_guild_stickers(self.id, stickers), self._http
        )

    async def clone_emoji(self, **payload: Any) -> Emoji:
        """Copy an emoji from any guild into this guild.

        You need the `CREATE_EXPRESSIONS` permission here, and the source guild
        needs the `CLONE_EMOJI_ENABLED` feature. The copy keeps the source
        emoji's name.

        Args:
            **payload: The JSON body, normally `source_emoji_id` (the ID of the
                emoji to copy).

        Returns:
            The new emoji.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: The source guild doesn't allow cloning, or you lack the
                permission.
            NotFound: The source emoji doesn't exist.
            HTTPException: Cloning failed, for example because this guild has no
                emoji slots left.
        """
        if not self._http:
            raise RuntimeError("Cannot clone emoji without HTTPClient")
        data = await self._http.clone_guild_emoji(self.id, **payload)
        return _snapshot(Emoji.from_data, data, self._http, guild_id=self.id)

    async def clone_sticker(self, **payload: Any) -> Sticker:
        """Copy a sticker from any guild into this guild.

        You need the `CREATE_EXPRESSIONS` permission here, and the source guild
        needs the `CLONE_STICKER_ENABLED` feature. You don't need to be in the
        source guild.

        Args:
            **payload: The JSON body, normally `source_sticker_id` (the ID of the
                sticker to copy).

        Returns:
            The new sticker.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            Forbidden: The source guild doesn't allow cloning, or you lack the
                permission.
            NotFound: The source sticker doesn't exist.
            HTTPException: Cloning failed.
        """
        if not self._http:
            raise RuntimeError("Cannot clone sticker without HTTPClient")
        data = await self._http.clone_guild_sticker(self.id, **payload)
        return _snapshot(Sticker.from_data, data, self._http, guild_id=self.id)

    async def search_messages(
        self,
        *,
        channel_ids: list[int | str] | None = None,
        channel_id: list[int | str] | None = None,
        hits_per_page: int | None = None,
        page: int | None = None,
        cursor: list[str] | None = None,
        min_id: int | str | None = None,
        max_id: int | str | None = None,
        content: str | None = None,
        contents: list[str] | None = None,
        exact_phrases: list[str] | None = None,
        exclude_channel_id: list[int | str] | None = None,
        author_id: list[int | str] | None = None,
        exclude_author_id: list[int | str] | None = None,
        author_type: list[SearchAuthorType] | None = None,
        exclude_author_type: list[SearchAuthorType] | None = None,
        mentions: list[int | str] | None = None,
        exclude_mentions: list[int | str] | None = None,
        mention_everyone: bool | None = None,
        pinned: bool | None = None,
        has: list[SearchContentType] | None = None,
        exclude_has: list[SearchContentType] | None = None,
        embed_type: list[SearchEmbedType] | None = None,
        exclude_embed_type: list[SearchEmbedType] | None = None,
        embed_provider: list[str] | None = None,
        exclude_embed_provider: list[str] | None = None,
        link_hostname: list[str] | None = None,
        exclude_link_hostname: list[str] | None = None,
        attachment_filename: list[str] | None = None,
        exclude_attachment_filename: list[str] | None = None,
        attachment_extension: list[str] | None = None,
        exclude_attachment_extension: list[str] | None = None,
        sort_by: SearchSortBy | None = None,
        sort_order: SearchSortOrder | None = None,
        include_nsfw: bool | None = None,
    ) -> SearchResponse:
        """Search the indexed messages of this guild.

        Only channels where you have `VIEW_CHANNEL` and `READ_MESSAGE_HISTORY`
        are searched. All filters are optional; list filters marked "all" must
        all match, the others match any value.

        Args:
            channel_ids: Channel IDs to search in (at most 500).
            channel_id: An alias of `channel_ids`.
            hits_per_page: The number of messages per page (1 to 25, default
                25).
            page: The page number (1 to 400, default 1).
            cursor: Not used for paging by Fluxer; leave it out.
            min_id: Only match messages with an ID above this (exclusive).
            max_id: Only match messages with an ID below this (exclusive).
            content: The free-text query (1 to 1024 characters).
            contents: Alternative free-text queries (at most 100).
            exact_phrases: Phrases that must all appear (at most 10).
            exclude_channel_id: Channel IDs to skip (at most 500).
            author_id: Author user IDs to match (at most 100).
            exclude_author_id: Author user IDs to skip (at most 100).
            author_type: Author types to match: ``"user"``, ``"bot"`` or
                ``"webhook"``.
            exclude_author_type: Author types to skip.
            mentions: User IDs that must all be mentioned (at most 100).
            exclude_mentions: User IDs whose mention excludes a message.
            mention_everyone: Only match messages with (or without) an everyone
                mention.
            pinned: Only match pinned (or unpinned) messages.
            has: Content types that must all be present, such as ``"image"``,
                ``"file"``, ``"embed"`` or ``"link"``.
            exclude_has: Content types that must not be present.
            embed_type: Embed types that must all be present.
            exclude_embed_type: Embed types to skip.
            embed_provider: Embed provider names that must all be present.
            exclude_embed_provider: Embed provider names to skip.
            link_hostname: Link hostnames that must all be present.
            exclude_link_hostname: Link hostnames to skip.
            attachment_filename: Attachment filenames that must all be present.
            exclude_attachment_filename: Attachment filenames to skip.
            attachment_extension: Attachment extensions that must all be present.
            exclude_attachment_extension: Attachment extensions to skip.
            sort_by: The field to sort by (default timestamp).
            sort_order: ``"asc"`` (oldest first) or ``"desc"`` (newest first,
                the default).
            include_nsfw: Whether age-restricted channels can give results
                (default `False`).

        Returns:
            The matching messages and their channels, or an indexing response
            when the guild's search index isn't ready yet.

        Raises:
            RuntimeError: The guild has no HTTP client attached.
            HTTPException: The search failed, for example because a filter
                exceeds its limit.
        """
        if not self._http:
            raise RuntimeError("Cannot search messages without HTTPClient")
        data = await self._http.search_messages(
            scope="current",
            context_guild_id=self.id,
            channel_ids=channel_ids,
            channel_id=channel_id,
            hits_per_page=hits_per_page,
            page=page,
            cursor=cursor,
            min_id=min_id,
            max_id=max_id,
            content=content,
            contents=contents,
            exact_phrases=exact_phrases,
            exclude_channel_id=exclude_channel_id,
            author_id=author_id,
            exclude_author_id=exclude_author_id,
            author_type=author_type,
            exclude_author_type=exclude_author_type,
            mentions=mentions,
            exclude_mentions=exclude_mentions,
            mention_everyone=mention_everyone,
            pinned=pinned,
            has=has,
            exclude_has=exclude_has,
            embed_type=embed_type,
            exclude_embed_type=exclude_embed_type,
            embed_provider=embed_provider,
            exclude_embed_provider=exclude_embed_provider,
            link_hostname=link_hostname,
            exclude_link_hostname=exclude_link_hostname,
            attachment_filename=attachment_filename,
            exclude_attachment_filename=exclude_attachment_filename,
            attachment_extension=attachment_extension,
            exclude_attachment_extension=exclude_attachment_extension,
            sort_by=sort_by,
            sort_order=sort_order,
            include_nsfw=include_nsfw,
        )
        return parse_search_response(data, self._http)

    def __str__(self) -> str:
        """Return the guild name, or ``Guild(<id>)`` when the name is unknown."""
        return self.name or f"Guild({self.id})"


__all__ = ("Guild",)
