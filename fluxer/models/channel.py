"""The unified `Channel` model and `ChannelFollowerStats`.

Fluxer has one channel object for every channel type, so `Channel` covers
text, voice, category, announcement, forum, media and link channels,
threads, DMs and group DMs.
"""

from __future__ import annotations

from .._model_factory import _snapshot

from dataclasses import dataclass, field
from datetime import datetime, timezone
from collections.abc import AsyncIterator, Callable, Generator, Sequence
from typing import TYPE_CHECKING, Any, Literal

from .._types import UNSET, UnsetType
from ..permissions import (
    ChannelPermissionOverwrite,
    PermissionOverwrite,
    PermissionOverwritePayload,
    PermissionOverwriteType,
    Permissions,
    _effective_permissions,
    parse_permission_overwrite,
)
from ..utils import process_embed_args
from .member import GuildMember
from .message import Message, PartialMessage, ReferenceLike, _reference_payload
from .role import Role
from .forum import (
    EmojiInput,
    ForumPostData,
    ForumTag,
    ThreadWithMessage,
    _emoji_fields,
    _emoji_from_fields,
)
from .reaction import PartialEmoji
from .thread import (
    ThreadArchiveDuration,
    ThreadMember,
    ThreadMetadata,
    ThreadSearchResult,
)
from .user import User
from .webhook import Webhook

from ..enums import (
    THREAD_CHANNEL_TYPES,
    ChannelType,
    ForumLayoutType,
    ForumOrderType,
)
from ..flags import ChannelFlags
from ..invite import Invite
from ..fluxer_models import (
    SearchAuthorType,
    SearchContentType,
    SearchEmbedType,
    SearchResponse,
    SearchSortBy,
    SearchSortOrder,
    parse_search_response,
)
from ..utils import datetime_to_snowflake, snowflake_to_datetime

if TYPE_CHECKING:
    from ..state import ConnectionState
    from ..client import Client
    from ..file import File
    from ..http import HTTPClient
    from ..voice import VoiceClient
    from .embed import Embed
    from .guild import Guild


class _TypingContext:
    def __init__(self, channel: Channel) -> None:
        self.channel: Channel = channel

    def __await__(self) -> Generator[Any, None, None]:
        return self._send().__await__()

    async def __aenter__(self) -> _TypingContext:
        await self._send()
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def _send(self) -> None:
        await self.channel.trigger_typing()


@dataclass(slots=True)
class ChannelFollowerStats:
    """How many channels follow an announcement channel.

    Returned by `Channel.follower_stats()`.

    Attributes:
        channel_count: The number of channels that follow it.
        guild_count: The number of guilds those channels are in.
    """

    channel_count: int
    guild_count: int


def _sort_order(value: Any) -> ForumOrderType | int | None:
    if value is None:
        return None
    try:
        return ForumOrderType(value)
    except ValueError:
        return int(value)


def _tag_id(tag: ForumTag | int) -> str:
    return str(tag.id if isinstance(tag, ForumTag) else int(tag))


@dataclass(slots=True)
class Channel:
    """A Fluxer channel of any type.

    Fluxer uses one channel object for every type: guild text, voice,
    category, announcement, forum, media and link channels, threads, DMs and
    group DMs. `TextChannel`, `VoiceChannel`, `Thread`, `ForumChannel` and the
    other familiar names are aliases of this class. Check `type` (or
    `is_thread`, `is_forum`, `is_dm`, ...) to tell them apart. Fields that
    don't apply to a channel's type keep their default (`None`, `0`, `False`
    or empty).

    You get channels from `Guild.channels`, `Client.get_channel()`,
    `Message.channel` and similar; don't create them yourself. Channels
    compare equal and hash by ID.

    Attributes:
        id: The channel ID.
        type: The channel type as an integer; compare it with
            [ChannelType][fluxer.ChannelType].
        name: The channel name. `None` for DMs and for group DMs without a
            name.
        guild_id: The ID of the guild the channel is in, or `None` for DMs
            and group DMs.
        position: The sort position. Guild channels other than threads only.
        topic: The channel topic, or `None`. For forum and media channels
            this is the posting guidelines.
        nsfw: Whether the channel is age-restricted, or a group DM is marked
            for mature content.
        parent_id: The ID of the parent category, or of the parent channel
            for a thread. `None` for a top-level channel.
        url: The destination URL. Link channels only.
        icon_hash: The icon hash. Group DMs only.
        rtc_region: The voice region ID, or `None` for automatic. Voice
            channels only.
        last_pin_timestamp: When a message was last pinned, as an ISO 8601
            string, or `None` if nothing was ever pinned.
        content_warning_text: The content warning text set on this channel,
            or `None` when it inherits.
        bitrate: The bitrate in bits per second. Voice channels only.
        user_limit: The most members allowed in the channel at once, `0` for
            no limit. Voice channels only.
        voice_connection_limit: The most voice connections one user can have
            at once. Voice channels only.
        owner_id: The ID of the group DM owner or the thread creator. `None`
            for other types.
        last_message_id: The ID of the most recent message, or `None` when
            there is none or it isn't known.
        nsfw_override: Whether this channel overrides the inherited age
            restriction, or `None` when it inherits.
        content_warning_level: The content warning level set on this
            channel.
        rate_limit_per_user: The slowmode delay in seconds, `0` for none.
            `slowmode_delay` is an alias.
        permission_overwrites: The raw permission overwrite payloads. Guild
            channels other than threads only. `overwrites` gives typed
            records.
        nicks: Group DM nicknames keyed by user ID string (1 to 32
            characters each). Group DMs only.
        recipients: The other recipients of a DM or group DM.
        flags: The channel flags. Used by forum and media channels and
            threads; on a thread only `pinned` is ever set.
        thread_metadata: The archive and lock state. Threads only.
        message_count: The number of messages in a thread, not counting a
            forum post's first message. Threads only.
        total_message_sent: The number of messages ever sent in a thread.
            Threads only.
        member_count: The number of thread members, counted up to 50.
            Threads only.
        applied_tags: The IDs of the forum tags on a forum or media post (at
            most 5).
        member_ids_preview: The IDs of the latest members to join a forum
            post, newest first (at most 8).
        available_tags: The tags posts can use (at most 20). Forum and media
            channels only.
        default_reaction_emoji: The reaction clients show on each post, or
            `None`. Forum and media channels only.
        default_sort_order: The default post sort order, or `None`. Forum
            and media channels only.
        default_forum_layout: The default post layout as an integer. Forum
            channels only; `default_layout` gives the enum.
        default_tag_setting: The default tag matching of a post search,
            ``"match_some"`` or ``"match_all"``. Forum and media channels
            only.
        default_auto_archive_duration: The stored default thread archive
            duration in minutes, or `None`. Fluxer does not apply it to new
            threads.
        default_thread_rate_limit_per_user: The slowmode delay in seconds
            that new threads get, or `None`. `default_thread_slowmode_delay`
            gives it with `0` for unset.
    """

    id: int
    type: int
    name: str | None = None
    guild_id: int | None = None
    position: int | None = None
    topic: str | None = None
    nsfw: bool = False
    parent_id: int | None = None

    url: str | None = None
    icon_hash: str | None = None
    rtc_region: str | None = None
    last_pin_timestamp: str | None = None
    content_warning_text: str | None = None
    bitrate: int | None = None
    user_limit: int | None = None
    voice_connection_limit: int | None = None
    owner_id: int | None = None
    last_message_id: int | None = None
    nsfw_override: bool | None = None
    content_warning_level: int = 0
    rate_limit_per_user: int = 0
    permission_overwrites: list[PermissionOverwritePayload] = field(
        default_factory=list
    )
    nicks: dict[str, str] = field(default_factory=dict)
    recipients: list[User] = field(default_factory=list)
    flags: ChannelFlags = field(default_factory=ChannelFlags)
    thread_metadata: ThreadMetadata | None = None
    message_count: int | None = None
    total_message_sent: int | None = None
    member_count: int | None = None
    applied_tags: list[int] = field(default_factory=list)
    member_ids_preview: list[int] = field(default_factory=list)
    available_tags: list[ForumTag] = field(default_factory=list)
    default_reaction_emoji: PartialEmoji | None = None
    default_sort_order: ForumOrderType | int | None = None
    default_forum_layout: int | None = None
    default_tag_setting: str | None = None
    default_auto_archive_duration: int | None = None
    default_thread_rate_limit_per_user: int | None = None

    _state: ConnectionState | None = field(default=None, repr=False, compare=False)
    _http: HTTPClient | None = field(default=None, repr=False)
    _guild: Guild | None = field(default=None, repr=False)
    _me: ThreadMember | None = field(default=None, repr=False, compare=False)
    _thread_members: dict[int, ThreadMember] = field(
        default_factory=dict, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        """Wrap an integer `flags` value in `ChannelFlags`."""
        self.flags = ChannelFlags(self.flags)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> Channel:
        """Build a channel from a Fluxer channel payload.

        Args:
            data: The channel payload.
            http: The HTTP client used for API calls on the channel, or `None`.

        Returns:
            The parsed channel.
        """
        return cls(
            id=int(data["id"]),
            type=data["type"],
            name=data.get("name"),
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
            position=data.get("position"),
            topic=data.get("topic"),
            nsfw=data.get("nsfw", False),
            parent_id=int(data["parent_id"]) if data.get("parent_id") else None,
            url=data.get("url", None),
            icon_hash=data.get("icon", None),
            rtc_region=data.get("rtc_region", None),
            last_pin_timestamp=data.get("last_pin_timestamp", None),
            content_warning_text=data.get("content_warning_text", None),
            bitrate=data.get("bitrate", None),
            user_limit=data.get("user_limit", None),
            voice_connection_limit=data.get("voice_connection_limit", None),
            owner_id=int(data["owner_id"])
            if data.get("owner_id") is not None
            else None,
            last_message_id=int(data["last_message_id"])
            if data.get("last_message_id") is not None
            else None,
            nsfw_override=data.get("nsfw_override", None),
            content_warning_level=data.get("content_warning_level", 0),
            rate_limit_per_user=data.get("rate_limit_per_user", 0),
            permission_overwrites=[
                parse_permission_overwrite(item)
                for item in data.get("permission_overwrites", [])
            ],
            nicks=dict(data.get("nicks", {})),
            recipients=[
                User.from_data(user, http) for user in data.get("recipients", [])
            ],
            flags=ChannelFlags(int(data.get("flags", 0) or 0)),
            thread_metadata=ThreadMetadata.from_data(data["thread_metadata"])
            if isinstance(data.get("thread_metadata"), dict)
            else None,
            message_count=data.get("message_count"),
            total_message_sent=data.get("total_message_sent"),
            member_count=data.get("member_count"),
            applied_tags=[int(tag) for tag in data.get("applied_tags", [])],
            member_ids_preview=[
                int(item) for item in data.get("member_ids_preview", [])
            ],
            available_tags=[
                ForumTag.from_data(tag, http) for tag in data.get("available_tags", [])
            ],
            default_reaction_emoji=_emoji_from_fields(
                data.get("default_reaction_emoji") or {}, http
            ),
            default_sort_order=_sort_order(data.get("default_sort_order")),
            default_forum_layout=data.get("default_forum_layout"),
            default_tag_setting=data.get("default_tag_setting"),
            default_auto_archive_duration=data.get("default_auto_archive_duration"),
            default_thread_rate_limit_per_user=data.get(
                "default_thread_rate_limit_per_user"
            ),
            _http=http,
            _state=getattr(http, "_state", None),
        )

    @property
    def guild(self) -> Guild | None:
        """The guild this channel is in.

        `None` for DMs and group DMs, or when the guild isn't cached.
        """
        if self._guild is not None:
            return self._guild
        return (
            self._state.guilds.get(self.guild_id)
            if self._state is not None and self.guild_id is not None
            else None
        )

    @property
    def mention(self) -> str:
        """The string that mentions this channel, such as ``<#123>``."""
        return f"<#{self.id}>"

    @property
    def created_at(self) -> datetime:
        """When the channel was created, in UTC, derived from its ID."""
        return snowflake_to_datetime(self.id)

    @property
    def is_text_channel(self) -> bool:
        """Whether this is a guild text channel."""
        return self.type == ChannelType.GUILD_TEXT

    @property
    def is_voice_channel(self) -> bool:
        """Whether this is a guild voice channel."""
        return self.type == ChannelType.GUILD_VOICE

    @property
    def is_dm(self) -> bool:
        """Whether this is a one-to-one DM channel. Group DMs don't count."""
        return self.type == ChannelType.DM

    @property
    def is_category(self) -> bool:
        """Whether this is a category."""
        return self.type == ChannelType.GUILD_CATEGORY

    @property
    def is_forum(self) -> bool:
        """Whether this is a forum or media channel."""
        return self.type in (ChannelType.GUILD_FORUM, ChannelType.GUILD_MEDIA)

    def is_media(self) -> bool:
        """Return whether this is a media channel.

        A media channel is a forum whose posts focus on media and that can hide
        download options.

        Returns:
            `True` if the channel type is `GUILD_MEDIA`.
        """
        return self.type == ChannelType.GUILD_MEDIA

    @property
    def is_announcement(self) -> bool:
        """Whether this is an announcement channel, which other channels can follow."""
        return self.type == ChannelType.GUILD_ANNOUNCEMENT

    def is_news(self) -> bool:
        """Return whether this is an announcement channel.

        The equivalent name for `is_announcement`.

        Returns:
            The same value as `is_announcement`.
        """
        return self.is_announcement

    @property
    def default_layout(self) -> ForumLayoutType:
        """The default post layout of a forum channel.

        `ForumLayoutType.not_set` when none is stored, the value is unknown, or
        the channel isn't a forum.
        """
        try:
            return ForumLayoutType(self.default_forum_layout or 0)
        except ValueError:
            return ForumLayoutType.not_set

    @property
    def default_thread_slowmode_delay(self) -> int:
        """The slowmode delay in seconds that new threads in this channel get.

        `0` when unset.
        """
        return self.default_thread_rate_limit_per_user or 0

    def get_tag(self, tag_id: int, /) -> ForumTag | None:
        """Get one of this forum's available tags by ID.

        Forum and media channels only; other channels have no tags.

        Args:
            tag_id: The tag ID.

        Returns:
            The tag, or `None` when the channel has no tag with that ID.
        """
        return next((tag for tag in self.available_tags if tag.id == tag_id), None)

    @property
    def is_thread(self) -> bool:
        """Whether this is a thread (announcement, public or private)."""
        return self.type in THREAD_CHANNEL_TYPES

    @property
    def archived(self) -> bool:
        """Whether this thread is archived. Always `False` for other channels."""
        return self.thread_metadata is not None and self.thread_metadata.archived

    @property
    def locked(self) -> bool:
        """Whether this thread is locked. Always `False` for other channels."""
        return self.thread_metadata is not None and self.thread_metadata.locked

    @property
    def parent(self) -> Channel | None:
        """The cached parent: a thread's channel, or a channel's category.

        `None` when there is no parent or it isn't cached.
        """
        if self.parent_id is None or self._state is None:
            return None
        return self._state.channels.get(self.parent_id)

    @property
    def me(self) -> ThreadMember | None:
        """The current user's membership in this thread.

        `None` when you aren't a member, it isn't known, or this isn't a thread.
        """
        return self._me

    @property
    def thread_members(self) -> list[ThreadMember]:
        """The cached members of this thread.

        Fluxer sends no full thread roster on connect, so this only holds
        members seen in Thread Members Update events since the thread was
        cached. Use `fetch_members()` for the full list.
        """
        return list(self._thread_members.values())

    @property
    def slowmode_delay(self) -> int:
        """How many seconds a member must wait between messages.

        `0` when slowmode is off. Alias of `rate_limit_per_user`.
        """
        return self.rate_limit_per_user

    @property
    def owner(self) -> GuildMember | None:
        """The cached guild member who created this thread.

        `None` for non-thread channels or when the member isn't cached.
        """
        if not self.is_thread or self.owner_id is None:
            return None
        guild = self.guild
        return guild.get_member(self.owner_id) if guild is not None else None

    @property
    def threads(self) -> list[Channel]:
        """The cached active threads whose parent is this channel.

        Archived threads leave the cache; use `archived_threads()` for those.
        """
        guild = self.guild
        if guild is None:
            return []
        return [t for t in guild._threads.values() if t.parent_id == self.id]

    def get_thread(self, thread_id: int, /) -> Channel | None:
        """Get a cached thread of this channel by ID.

        Args:
            thread_id: The thread ID.

        Returns:
            The thread, or `None` when it isn't cached or has another parent.
        """
        guild = self.guild
        thread = guild.get_thread(thread_id) if guild is not None else None
        if thread is None or thread.parent_id != self.id:
            return None
        return thread

    @property
    def starter_message(self) -> Message | None:
        """The cached message this thread was started from.

        A thread started from a message shares that message's ID. `None` when
        the message isn't cached or this isn't a thread.
        """
        if not self.is_thread or self._state is None:
            return None
        return self._state.messages.get(self.id)

    @property
    def overwrites(self) -> list[ChannelPermissionOverwrite]:
        """The channel's permission overwrites as typed, read-only records.

        In payload order. Empty for threads, DMs and group DMs.
        """
        return [
            ChannelPermissionOverwrite.from_data(overwrite)
            for overwrite in self.permission_overwrites
        ]

    def _require_guild_context(self) -> Guild:
        if self.guild_id is None:
            raise TypeError(
                "Permission overwrites are available only on guild channels"
            )
        guild = self.guild
        if guild is None:
            raise RuntimeError("Channel is missing its bound guild context")
        return guild

    def _resolve_overwrite_target(
        self,
        target: Role | GuildMember | User | int,
        overwrite_type: PermissionOverwriteType | int | None,
    ) -> tuple[int, PermissionOverwriteType]:
        guild = self._require_guild_context()
        explicit_type: PermissionOverwriteType | None = None
        if overwrite_type is not None:
            if isinstance(overwrite_type, bool):
                raise TypeError("Overwrite type must be ROLE or MEMBER")
            try:
                explicit_type = PermissionOverwriteType(overwrite_type)
            except (TypeError, ValueError) as exc:
                raise ValueError("Overwrite type must be ROLE or MEMBER") from exc

        inferred_type: PermissionOverwriteType
        target_id: int
        target_guild_id: int | None = None
        if isinstance(target, Role):
            target_id = target.id
            target_guild_id = target.guild_id
            inferred_type = PermissionOverwriteType.ROLE
        elif isinstance(target, GuildMember):
            target_id = target.user.id
            target_guild_id = target.guild_id
            inferred_type = PermissionOverwriteType.MEMBER
        elif isinstance(target, User):
            target_id = target.id
            inferred_type = PermissionOverwriteType.MEMBER
        elif isinstance(target, int) and not isinstance(target, bool):
            target_id = target
            if explicit_type is None:
                raise TypeError("A bare target ID requires an overwrite type")
            inferred_type = explicit_type
        else:
            raise TypeError("Target must be a Role, GuildMember, User, or integer ID")

        if target_id <= 0:
            raise ValueError("Overwrite target ID must be a positive integer snowflake")
        if target_guild_id is not None and target_guild_id != guild.id:
            raise ValueError("Overwrite target belongs to a different guild")
        if explicit_type is not None and explicit_type != inferred_type:
            raise ValueError("Explicit overwrite type conflicts with the target object")
        return target_id, inferred_type

    def overwrites_for(
        self,
        target: Role | GuildMember | User | int,
        *,
        type: PermissionOverwriteType | int | None = None,
    ) -> PermissionOverwrite:
        """Get the permission overwrite stored for one role or member.

        Reads the cached `permission_overwrites`; no request is made. Guild
        channels only.

        Args:
            target: The role, member or user, or a bare ID together with `type`.
            type: Whether a bare ID is a role or a member. Required for a bare
                ID, optional otherwise.

        Returns:
            An editable copy of the stored overwrite, or an empty overwrite when
            the target has none.

        Raises:
            TypeError: This isn't a guild channel, or the target can't hold an
                overwrite.
            RuntimeError: The channel's guild isn't available.
            ValueError: `type` conflicts with the target, or the target belongs
                to another guild.
        """
        target_id, target_type = self._resolve_overwrite_target(target, type)
        for overwrite in self.overwrites:
            if overwrite.id == target_id and overwrite.type == target_type:
                return overwrite.to_overwrite()
        return PermissionOverwrite()

    def permissions_for(self, member_or_user: GuildMember | User) -> Permissions:
        """Compute a member's effective permissions in this channel.

        Uses the cached guild owner, roles and this channel's overwrites; no
        request is made. The guild owner gets every permission.

        Args:
            member_or_user: The member, or a user to look up in the guild's
                member cache.

        Returns:
            The effective permissions. Empty for a member of another guild, or a
            user the complete member cache shows isn't a member.

        Raises:
            TypeError: This isn't a guild channel, or the argument isn't a member
                or user.
            RuntimeError: Something needed isn't cached: the user's membership
                (with an incomplete member cache), the guild owner, one of the
                member's roles, or a thread's parent channel.

        Note:
            Threads have no overwrites of their own. Fluxer resolves them with
            their parent channel's permissions, so this delegates to `parent`.
        """
        if self.is_thread:
            parent = self.parent
            if parent is None:
                raise RuntimeError("Thread parent channel is not cached")
            return parent.permissions_for(member_or_user)
        guild = self._require_guild_context()
        member: GuildMember | None
        if isinstance(member_or_user, GuildMember):
            if member_or_user.guild_id not in (None, guild.id):
                return Permissions(0)
            member = member_or_user
        elif isinstance(member_or_user, User):
            member = guild.get_member(member_or_user.id)
            if member is None:
                if not guild.member_cache_complete:
                    raise RuntimeError(
                        "Guild member cache is incomplete; supply a GuildMember or request the full roster"
                    )
                return Permissions(0)
        else:
            raise TypeError("permissions_for requires a GuildMember or User")

        if guild.owner_id is None:
            raise RuntimeError("Guild owner snapshot is incomplete")
        if member.user.id == guild.owner_id:
            return Permissions((1 << 64) - 1)

        required_role_ids = {guild.id, *member.roles}
        missing_role_ids = {
            role_id for role_id in required_role_ids if guild.get_role(role_id) is None
        }
        if missing_role_ids:
            missing = ", ".join(str(role_id) for role_id in sorted(missing_role_ids))
            raise RuntimeError(f"Guild role snapshot is incomplete; missing: {missing}")

        return _effective_permissions(
            {"id": guild.id, "owner_id": guild.owner_id},
            {"roles": member.roles},
            [
                {"id": role.id, "permissions": role.permissions}
                for role_id in required_role_ids
                if (role := guild.get_role(role_id)) is not None
            ],
            member.user.id,
            {"permission_overwrites": self.permission_overwrites},
        )

    async def set_permissions(
        self,
        target: Role | GuildMember | User | int,
        *,
        overwrite: PermissionOverwrite | None | UnsetType = UNSET,
        type: PermissionOverwriteType | int | None = None,
        **permissions: bool | None,
    ) -> None:
        """Create, replace or delete the permission overwrite for one role or member.

        Pass either `overwrite` or permission keywords, not both. Guild channels
        other than threads only. You need the `MANAGE_ROLES` permission in the
        channel, and unless you have `ADMINISTRATOR` you can only allow (or stop
        denying) permissions you have yourself. `permission_overwrites` is
        updated in place on success.

        Args:
            target: The role, member or user, or a bare ID together with `type`.
            overwrite: The complete overwrite to store, or `None` to delete the
                target's overwrite.
            type: Whether a bare ID is a role or a member. Required for a bare
                ID, optional otherwise.
            **permissions: Permission names set to `True` (allow), `False`
                (deny) or `None` (inherit), used to build the overwrite, e.g.
                `send_messages=False`.

        Raises:
            TypeError: Both or neither of `overwrite` and permission keywords
                were given, or an argument has the wrong type.
            RuntimeError: The channel has no guild or HTTP client.
            ValueError: A permission name or the target is invalid.
            Forbidden: You lack the permission to edit overwrites here.
            HTTPException: Editing the overwrite failed.
        """
        target_id, target_type = self._resolve_overwrite_target(target, type)
        if not isinstance(overwrite, UnsetType) and permissions:
            raise TypeError("Pass either overwrite or permission keywords, not both")
        if isinstance(overwrite, UnsetType):
            if not permissions:
                raise TypeError("Provide an overwrite, permission keywords, or None")
            resolved_overwrite: PermissionOverwrite | None = PermissionOverwrite(
                **permissions
            )
        elif overwrite is None:
            resolved_overwrite = None
        elif isinstance(overwrite, PermissionOverwrite):
            resolved_overwrite = overwrite
        else:
            raise TypeError("overwrite must be PermissionOverwrite or None")

        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        if resolved_overwrite is None:
            await self._http.delete_channel_permissions(self.id, target_id)
            self.permission_overwrites = [
                item
                for item in self.permission_overwrites
                if int(item["id"]) != target_id
            ]
            return

        allow, deny = resolved_overwrite.pair()
        await self._http.edit_channel_permissions(
            self.id,
            target_id,
            allow=allow,
            deny=deny,
            type=int(target_type),
        )
        stored = ChannelPermissionOverwrite(
            id=target_id,
            type=target_type,
            allow=allow,
            deny=deny,
        ).to_dict()
        self.permission_overwrites = [
            item for item in self.permission_overwrites if int(item["id"]) != target_id
        ]
        self.permission_overwrites.append(stored)

    async def send(
        self,
        content: str | None = None,
        *,
        embed: Embed | None = None,
        embeds: list[Embed] | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        message_reference: dict[str, Any] | None = None,
        allowed_mentions: Any | None = None,
        mention_author: bool | None = None,
        reference: ReferenceLike | None = None,
        **kwargs: Any,
    ) -> Message:
        """Send a message to this channel.

        Works in any channel you can send messages in: text, voice, announcement
        channels, threads, DMs and group DMs. Use `create_post()` in forum and
        media channels.

        Args:
            content: The message text.
            embed: A single embed. Can't be combined with `embeds`.
            embeds: A list of embeds.
            file: A single file to attach. When given, `files` is ignored.
            files: A list of files to attach.
            message_reference: A raw message reference dict. Prefer `reference`.
            allowed_mentions: An [AllowedMentions][fluxer.AllowedMentions] merged
                over the client's default, or a raw allowed mentions dict.
            mention_author: Whether a reply mentions the author of the message
                it replies to. Overrides `replied_user` of `allowed_mentions`.
            reference: A [Message][fluxer.Message], `PartialMessage` or
                [MessageReference][fluxer.MessageReference] to reply to, or to
                forward when its type is `MessageReferenceType.forward`.
            **kwargs: Other message fields: `flags`, `nonce`, `sticker_ids`,
                `tts` and `favorite_meme_id`.

        Returns:
            The message that was sent.

        Raises:
            TypeError: Both `reference` and `message_reference` were given, or
                `reference` has an unsupported type.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't send messages in this channel.
            HTTPException: Sending the message failed.

        Example:
            ```python
            await channel.send("Hello!", file=fluxer.File("image.png"))
            await channel.send("Files:", files=[fluxer.File("a.txt"), fluxer.File("b.txt")])
            await channel.send(embed=fluxer.Embed(title="Title"))
            ```
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        # Auto-convert single embed to embeds list
        combined_kwargs = {"embed": embed, "embeds": embeds, **kwargs}
        combined_kwargs = process_embed_args(combined_kwargs)
        if reference is not None:
            if message_reference is not None:
                raise TypeError("pass either reference or message_reference, not both")
            message_reference = _reference_payload(reference)

        # Handle file/files parameter - convert File objects to dict format
        file_list: list[dict[str, Any]] | None = None
        if file is not None:
            file_list = [file.to_dict()]
        elif files is not None:
            file_list = [f.to_dict() for f in files]

        data = await self._http.send_message(
            self.id,
            content=content,
            files=file_list,
            message_reference=message_reference,
            allowed_mentions=allowed_mentions,
            mention_author=mention_author,
            **combined_kwargs,
        )
        msg = _snapshot(Message.from_data, data, self._http)
        msg._channel = self
        msg._cache_guild(self.guild)
        return msg

    async def fetch_message(self, message_id: int | str) -> Message:
        """Fetch one message from this channel by ID.

        Args:
            message_id: The message ID.

        Returns:
            The message.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't read messages in this channel.
            NotFound: The message doesn't exist or is older than your history
                cutoff.
            HTTPException: Fetching the message failed.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        data = await self._http.get_message(self.id, message_id)
        msg = _snapshot(Message.from_data, data, self._http)
        msg._channel = self
        msg._cache_guild(self.guild)
        return msg

    async def fetch_messages(self, limit: int = 50) -> list[Message]:
        """Fetch the most recent messages in this channel, newest first.

        Args:
            limit: How many messages to fetch (1 to 100).

        Returns:
            The messages.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't read messages in this channel.
            HTTPException: Fetching the messages failed, for example in a forum
                or media channel.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        data = await self._http.get_messages(self.id, limit=limit)
        msgs = [_snapshot(Message.from_data, msg_data, self._http) for msg_data in data]
        for msg in msgs:
            msg._channel = self
            msg._cache_guild(self.guild)
        return msgs

    def get_partial_message(self, message_id: int | str) -> PartialMessage:
        """Create a `PartialMessage` for a message in this channel.

        No request is made. Useful to reply to, react to, edit or delete a
        message when you only know its ID.

        Args:
            message_id: The message ID.

        Returns:
            The partial message.
        """
        return PartialMessage(
            channel_id=self.id,
            id=int(message_id),
            _http=self._http,
            _channel=self,
            _guild=self.guild,
        )

    async def history(
        self,
        *,
        limit: int = 50,
        before: int | str | None = None,
        after: int | str | None = None,
        around: int | str | None = None,
    ) -> AsyncIterator[Message]:
        """Iterate over one page of this channel's messages, newest first.

        Pass at most one of `before`, `after` and `around`.

        Args:
            limit: How many messages to fetch (1 to 100).
            before: Only fetch messages before this message ID.
            after: Only fetch messages after this message ID.
            around: Fetch messages around this message ID. Fluxer ignores
                `before` and `after` when this is set.

        Yields:
            Each message in the page.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't read messages in this channel.
            HTTPException: Fetching the messages failed.

        Note:
            Unlike the equivalent `history()`, this makes a single request and
            does not page past `limit`, so `limit` can't exceed 100 or be
            `None`.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        data = await self._http.get_messages(
            self.id,
            limit=limit,
            before=before,
            after=after,
            around=around,
        )
        for msg_data in data:
            msg = _snapshot(Message.from_data, msg_data, self._http)
            msg._channel = self
            msg._cache_guild(self.guild)
            yield msg

    async def purge(
        self,
        *,
        limit: int = 50,
        check: Callable[[Message], bool] | None = None,
        before: int | str | None = None,
        after: int | str | None = None,
        around: int | str | None = None,
    ) -> list[Message]:
        """Delete recent messages, optionally only those passing `check`.

        Fetches one page with `history()`, then deletes the selected messages
        with a single bulk delete. Guild channels only; you need the
        `MANAGE_MESSAGES` permission.

        Args:
            limit: How many recent messages to look at (1 to 100).
            check: A function called with each message; only messages for which
                it returns `True` are deleted. `None` deletes every message.
            before: Only look at messages before this message ID.
            after: Only look at messages after this message ID.
            around: Look at messages around this message ID.

        Returns:
            The messages that were deleted.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to delete messages here.
            HTTPException: Fetching or deleting the messages failed.
        """
        deleted: list[Message] = []
        async for message in self.history(
            limit=limit,
            before=before,
            after=after,
            around=around,
        ):
            if check is None or check(message):
                deleted.append(message)

        if deleted:
            if self._http is None:
                raise RuntimeError("Channel is not bound to an HTTP client")
            await self._http.delete_messages(
                self.id, [message.id for message in deleted]
            )
        return deleted

    async def fetch_pinned_messages(
        self,
        *,
        limit: int | None = None,
        before: str | None = None,
    ) -> list[Message]:
        """Fetch one page of this channel's pinned messages, newest pin first.

        Args:
            limit: How many pins to return (1 to 50, default 50).
            before: Only return messages pinned before this time, as an ISO 8601
                string.

        Returns:
            The pinned messages.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't read messages in this channel.
            HTTPException: Fetching the pins failed, for example in a forum or
                media channel.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        data = await self._http.get_pinned_messages(self.id, limit=limit, before=before)
        msgs = [
            _snapshot(Message.from_data, msg_data.get("message", msg_data), self._http)
            for msg_data in data["items"]
        ]
        for msg in msgs:
            msg._channel = self
            msg._guild = self.guild
        return msgs

    async def ack_pins(self) -> None:
        """Mark this channel's pins as seen by the current account.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            HTTPException: Acknowledging the pins failed.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")
        if hasattr(self._http, "ack_pins"):
            await self._http.ack_pins(self.id)
        else:
            await self._http.acknowledge_pins(self.id)

    async def invites(self) -> list[Invite]:
        """Fetch this channel's invites, newest first.

        In a guild channel you need the `MANAGE_CHANNELS` permission; in a group
        DM you must own it.

        Returns:
            The channel's invites.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to list invites here.
            HTTPException: Fetching the invites failed.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")
        data = await self._http.get_channel_invites(self.id)
        return [Invite.from_data(item, self._http) for item in data]

    async def create_invite(self, **kwargs: Any) -> Invite:
        """Create an invite to this channel.

        In a guild channel you need the `CREATE_INSTANT_INVITE` permission; in a
        group DM you must be a recipient. Unless `unique` is set, Fluxer may
        return an existing invite with the same settings.

        Args:
            **kwargs: Invite settings sent as the JSON body: `max_uses` (0 to
                100, 0 for unlimited), `max_age` (lifetime in seconds, 0 to
                604800, 0 for never), `unique` and `temporary`.

        Returns:
            The invite.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to create invites here.
            HTTPException: Creating the invite failed.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")
        data = await self._http.create_channel_invite(self.id, **kwargs)
        return Invite.from_data(data, self._http)

    async def delete_messages(self, message_ids: list[int | str]) -> None:
        """Delete up to 100 messages in this channel in one request.

        Guild channels only. You need the `MANAGE_MESSAGES` permission. Messages
        of any age can be deleted, and IDs that match nothing are skipped.

        Args:
            message_ids: The IDs of the messages to delete (1 to 100).

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to delete messages here.
            HTTPException: Deleting failed, for example because the list is empty
                or this is a DM.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        await self._http.delete_messages(self.id, message_ids)

    async def trigger_typing(self) -> None:
        """Show the typing indicator in this channel once.

        In a guild channel you need `SEND_MESSAGES`, or
        `SEND_MESSAGES_IN_THREADS` in a thread.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't send messages in this channel.
            HTTPException: The request failed.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")

        return await self._http.trigger_typing(self.id)

    def typing(self) -> _TypingContext:
        """Return a helper that shows the typing indicator.

        Use it as ``async with channel.typing():`` or ``await channel.typing()``.
        Either form sends one typing request when entered or awaited.

        Returns:
            The typing helper.

        Note:
            Unlike the equivalent, the indicator is not refreshed while the
            `async with` block runs, so it can disappear during long work.
        """
        return _TypingContext(self)

    async def search_messages(
        self,
        *,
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
    ) -> SearchResponse:
        """Search the indexed messages of this channel.

        In a guild channel you need `VIEW_CHANNEL`; without
        `READ_MESSAGE_HISTORY` you only get messages after the guild's history
        cutoff. All filters are optional; list filters marked "all" must all
        match, the others match any value.

        Args:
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

        Returns:
            The matching messages, or an indexing response when the search index
            isn't ready yet.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            HTTPException: The search failed, for example because a filter
                exceeds its limit.
        """
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")
        data = await self._http.search_messages(
            scope="current",
            context_channel_id=self.id,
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
        )
        return parse_search_response(data, self._http)

    def _require_http(self) -> HTTPClient:
        if self._http is None:
            raise RuntimeError("Channel is not bound to an HTTP client")
        return self._http

    def _require_thread(self, action: str) -> HTTPClient:
        if not self.is_thread:
            raise TypeError(f"Only threads can {action} (type={self.type})")
        return self._require_http()

    def _bind_thread(self, data: dict[str, Any], http: HTTPClient) -> Channel:
        thread = _snapshot(Channel.from_data, data, http)
        if thread.guild_id is None:
            thread.guild_id = self.guild_id
        thread._guild = self._guild
        member = data.get("member")
        if isinstance(member, dict):
            thread._me = self._own_thread_member(member, thread.id)
        return thread

    def _own_thread_member(
        self, data: dict[str, Any], thread_id: int
    ) -> ThreadMember | None:
        # Own memberships in thread lists may omit user_id; fill in the session
        # user, and skip the membership when that is unknown (unbound channel).
        user = self._state.user if self._state is not None else None
        if data.get("user_id") is None and user is None:
            return None
        return self._thread_member(
            data, thread_id, user_id=user.id if user is not None else None
        )

    def _thread_member(
        self, data: dict[str, Any], thread_id: int, *, user_id: int | None = None
    ) -> ThreadMember:
        member = ThreadMember.from_data(
            data,
            thread_id=thread_id,
            user_id=user_id,
            guild_id=self.guild_id,
            state=self._state,
        )
        guild_member = data.get("member")
        if isinstance(guild_member, dict) and isinstance(
            guild_member.get("user"), dict
        ):
            member._member = GuildMember.from_data(
                guild_member, self._http, guild_id=self.guild_id
            )
        return member

    async def edit(
        self,
        *,
        name: str | UnsetType = UNSET,
        type: ChannelType | UnsetType = UNSET,
        topic: str | None | UnsetType = UNSET,
        nsfw: bool | UnsetType = UNSET,
        slowmode_delay: int | None | UnsetType = UNSET,
        default_auto_archive_duration: ThreadArchiveDuration | None | UnsetType = UNSET,
        default_thread_slowmode_delay: int | None | UnsetType = UNSET,
        archived: bool | UnsetType = UNSET,
        locked: bool | UnsetType = UNSET,
        invitable: bool | UnsetType = UNSET,
        auto_archive_duration: ThreadArchiveDuration | UnsetType = UNSET,
        available_tags: Sequence[ForumTag] | UnsetType = UNSET,
        default_reaction_emoji: EmojiInput | None | UnsetType = UNSET,
        default_layout: ForumLayoutType | None | UnsetType = UNSET,
        default_sort_order: ForumOrderType | None | UnsetType = UNSET,
        default_tag_setting: str | None | UnsetType = UNSET,
        require_tag: bool | UnsetType = UNSET,
        hide_media_download_options: bool | UnsetType = UNSET,
        pinned: bool | UnsetType = UNSET,
        applied_tags: Sequence[ForumTag | int] | UnsetType = UNSET,
        reason: str | None = None,
    ) -> Channel:
        """Edit this channel or thread. Only the arguments you pass are sent.

        A guild channel needs `MANAGE_CHANNELS`. Thread owners and moderators can
        rename, archive, lock and change `auto_archive_duration` or `invitable`;
        any member can unarchive. Changing slowmode or unlocking needs a thread
        moderator. This object is not updated; use the returned channel.

        Args:
            name: The new name (1 to 100 characters for a thread).
            type: `ChannelType.GUILD_TEXT` or `ChannelType.GUILD_ANNOUNCEMENT`,
                to convert between a text and an announcement channel.
                Converting back to text removes every follow.
            topic: The new topic, or `None` to clear it.
            nsfw: Whether the channel is age-restricted.
            slowmode_delay: The slowmode delay in seconds (0 to 21600). `None`
                sets 0 on a thread.
            default_auto_archive_duration: The stored default archive duration
                for threads in a text or announcement channel, or `None` to
                clear it.
            default_thread_slowmode_delay: The slowmode delay copied to new
                threads in this channel, or `None` to clear it.
            archived: Whether the thread is archived. Threads only.
            locked: Whether only moderators can act in the thread. Threads only.
            invitable: Whether non-moderators can add members to a private
                thread. Private threads only.
            auto_archive_duration: Minutes of inactivity before the thread
                archives. Threads only.
            available_tags: The complete tag set of a forum or media channel (at
                most 20). Tags from `available_tags` are kept, new
                [ForumTag][fluxer.ForumTag] objects are created, and tags left
                out are deleted.
            default_reaction_emoji: The reaction shown on each forum post, or
                `None` to clear it.
            default_layout: The forum's default post layout, or `None` to reset
                it to `not_set`. Media channels ignore it.
            default_sort_order: The forum's default post sort order, or `None` to
                clear it.
            default_tag_setting: ``"match_some"`` or ``"match_all"`` for post
                searches, or `None` to reset it to ``match_some``.
            require_tag: Whether new forum posts need a tag. Forum and media
                channels only.
            hide_media_download_options: Whether clients hide media download
                options. Media channels only.
            pinned: Whether this forum post is pinned in its channel. A channel
                has at most one pinned post.
            applied_tags: The complete set of tags (or tag IDs) on a forum post
                (at most 5).
            reason: The reason shown in the audit log.

        Returns:
            The updated channel.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission for one of the changes.
            NotFound: The channel no longer exists.
            HTTPException: Editing the channel failed.
        """
        http = self._require_http()
        payload: dict[str, Any] = {}
        if not isinstance(available_tags, UnsetType):
            payload["available_tags"] = [tag.to_dict() for tag in available_tags]
        if not isinstance(default_reaction_emoji, UnsetType):
            payload["default_reaction_emoji"] = (
                _emoji_fields(default_reaction_emoji)
                if default_reaction_emoji is not None
                else None
            )
        if not isinstance(default_layout, UnsetType):
            payload["default_forum_layout"] = (
                int(default_layout) if default_layout is not None else None
            )
        if not isinstance(default_sort_order, UnsetType):
            payload["default_sort_order"] = (
                int(default_sort_order) if default_sort_order is not None else None
            )
        if not isinstance(default_tag_setting, UnsetType):
            payload["default_tag_setting"] = default_tag_setting
        if not isinstance(applied_tags, UnsetType):
            payload["applied_tags"] = [_tag_id(tag) for tag in applied_tags]
        flags = self.flags.value
        for bit, enabled in (
            (1 << 1, pinned),
            (1 << 4, require_tag),
            (1 << 15, hide_media_download_options),
        ):
            if not isinstance(enabled, UnsetType):
                flags = flags | bit if enabled else flags & ~bit
        if flags != self.flags.value:
            payload["flags"] = flags
        if not isinstance(slowmode_delay, UnsetType):
            payload["rate_limit_per_user"] = slowmode_delay
        if not isinstance(default_auto_archive_duration, UnsetType):
            payload["default_auto_archive_duration"] = default_auto_archive_duration
        if not isinstance(default_thread_slowmode_delay, UnsetType):
            payload["default_thread_rate_limit_per_user"] = (
                default_thread_slowmode_delay
            )
        for key, value in (
            ("archived", archived),
            ("locked", locked),
            ("invitable", invitable),
            ("auto_archive_duration", auto_archive_duration),
        ):
            if not isinstance(value, UnsetType):
                payload[key] = value
        if not isinstance(type, UnsetType):
            payload["type"] = int(type)
        data = await http.modify_channel(
            self.id,
            name=name,
            topic=topic,
            nsfw=nsfw,
            reason=reason,
            **payload,
        )
        channel = _snapshot(Channel.from_data, data, http)
        channel._guild = self._guild
        channel._me = self._me
        channel._thread_members = dict(self._thread_members)
        return channel

    async def delete(self, *, reason: str | None = None) -> None:
        """Delete this channel or thread, close this DM, or leave this group DM.

        Deleting a guild channel needs `MANAGE_CHANNELS`; deleting a thread (and
        its messages) needs a thread moderator.

        Args:
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to delete this channel.
            NotFound: The channel no longer exists.
            HTTPException: Deleting the channel failed.
        """
        await self._require_http().delete_channel(self.id, reason=reason)

    async def create_thread(
        self,
        *,
        name: str,
        message: Any | None = None,
        auto_archive_duration: ThreadArchiveDuration | UnsetType = UNSET,
        type: ChannelType | int | None = None,
        reason: str | None = None,
        invitable: bool = True,
        slowmode_delay: int | None = None,
    ) -> Channel:
        """Start a thread in this text or announcement channel.

        With `message`, the thread starts from that message and is public (an
        announcement thread in an announcement channel); `type` and `invitable`
        are ignored, as Fluxer does not accept them there.

        Args:
            name: The thread name, 1 to 100 characters.
            message: The message, or its ID, to start the thread from.
            auto_archive_duration: Minutes of inactivity before archiving. When
                omitted Fluxer uses 4320; it does not apply the channel's
                `default_auto_archive_duration` to new threads.
            type: The thread type for a thread without a message. Defaults to
                `ChannelType.PRIVATE_THREAD`.
            reason: The reason shown in the audit log.
            invitable: Whether non-moderators can add members to a private
                thread.
            slowmode_delay: The slowmode delay in seconds. Defaults to the
                channel's `default_thread_slowmode_delay`.

        Returns:
            The created thread.

        Raises:
            TypeError: This is a forum or media channel; use `create_post()`.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to create threads here.
            HTTPException: Creating the thread failed.
        """
        if self.is_forum:
            raise TypeError(
                "Forum and media channels have posts; use create_post() to start one"
            )
        http = self._require_http()
        rate_limit: int | UnsetType = (
            UNSET if slowmode_delay is None else slowmode_delay
        )
        if message is not None:
            data = await http.start_thread_with_message(
                self.id,
                getattr(message, "id", message),
                name=name,
                auto_archive_duration=auto_archive_duration,
                rate_limit_per_user=rate_limit,
                reason=reason,
            )
        else:
            thread_type = ChannelType.PRIVATE_THREAD if type is None else type
            data = await http.start_thread_without_message(
                self.id,
                name=name,
                type=int(thread_type),
                auto_archive_duration=auto_archive_duration,
                invitable=invitable
                if thread_type == ChannelType.PRIVATE_THREAD
                else UNSET,
                rate_limit_per_user=rate_limit,
                reason=reason,
            )
        return self._bind_thread(data, http)

    async def follow(
        self, *, destination: Channel | int, reason: str | None = None
    ) -> Webhook:
        """Follow this announcement channel into a guild text channel.

        Fluxer creates a channel follower webhook in `destination` and copies
        every message published here into it from then on. You need
        `VIEW_CHANNEL` here and `VIEW_CHANNEL` and `MANAGE_WEBHOOKS` in
        `destination`. Delete the returned webhook to unfollow.

        Args:
            destination: The guild text channel (or its ID) that gets the copies.
            reason: The reason shown in the destination guild's audit log.

        Returns:
            The follower webhook, fetched after the follow is created.

        Raises:
            TypeError: This is not an announcement channel, or `destination` is
                a channel that isn't a guild text channel.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack a permission needed here or in `destination`.
            HTTPException: Following the channel failed.
        """
        if not self.is_announcement:
            raise TypeError(
                f"Only announcement channels can be followed (type={self.type})"
            )
        if (
            isinstance(destination, Channel)
            and destination.type != ChannelType.GUILD_TEXT
        ):
            raise TypeError(
                f"Follows go into a guild text channel (type={destination.type})"
            )
        http = self._require_http()
        target = (
            destination.id if isinstance(destination, Channel) else int(destination)
        )
        followed = await http.follow_channel(self.id, target, reason=reason)
        data = await http.get_webhook(followed["webhook_id"])
        return Webhook.from_data(data, http)

    async def follower_stats(self) -> ChannelFollowerStats:
        """Count the channels and guilds that follow this announcement channel.

        The counts can be up to 60 seconds old.

        Returns:
            The follower counts.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't view this channel.
            HTTPException: Fetching the counts failed, for example because this
                isn't an announcement channel.
        """
        data = await self._require_http().get_channel_follower_stats(self.id)
        return ChannelFollowerStats(
            channel_count=int(data["channel_count"]),
            guild_count=int(data["guild_count"]),
        )

    async def create_post(
        self,
        *,
        name: str,
        content: str | None = None,
        embed: Embed | None = None,
        embeds: list[Embed] | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        stickers: Sequence[Any] | None = None,
        allowed_mentions: Any | None = None,
        applied_tags: Sequence[ForumTag | int] | None = None,
        suppress_embeds: bool = False,
        auto_archive_duration: ThreadArchiveDuration | UnsetType = UNSET,
        slowmode_delay: int | None = None,
        reason: str | None = None,
    ) -> ThreadWithMessage:
        """Create a post in this forum or media channel.

        A post is a public thread with a first message, so it needs content, an
        embed, a file or a sticker. The equivalent is
        `ForumChannel.create_thread()`; on the unified `Channel` the two return
        different things, so posts have their own method.

        Args:
            name: The post title, 1 to 100 characters.
            content: The text of the first message.
            embed: A single embed for the first message.
            embeds: A list of embeds for the first message.
            file: A single file to attach.
            files: A list of files to attach.
            stickers: Stickers (or sticker IDs) to send, at most 3.
            allowed_mentions: The mention policy, merged over the client's
                default.
            applied_tags: Tags (or tag IDs) to apply, at most 5. Required when
                the channel has `flags.require_tag`.
            suppress_embeds: Whether to hide link embeds in the first message.
            auto_archive_duration: Minutes of inactivity before archiving.
                Fluxer defaults to 4320.
            slowmode_delay: The slowmode delay in seconds. Defaults to the
                channel's `default_thread_slowmode_delay`.
            reason: The reason shown in the audit log.

        Returns:
            The post and its first message.

        Raises:
            TypeError: This is not a forum or media channel.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to post here.
            HTTPException: Creating the post failed, for example because a
                required tag is missing.
        """
        if not self.is_forum:
            raise TypeError(
                f"Only forum and media channels have posts (type={self.type})"
            )
        http = self._require_http()
        embed_list = [embed] if embed is not None else embeds
        file_list: list[dict[str, Any]] | None = None
        if file is not None:
            file_list = [file.to_dict()]
        elif files is not None:
            file_list = [f.to_dict() for f in files]
        data = await http.start_forum_post(
            self.id,
            name=name,
            content=content,
            embeds=embed_list,
            files=file_list,
            sticker_ids=[getattr(item, "id", item) for item in stickers]
            if stickers is not None
            else None,
            allowed_mentions=allowed_mentions,
            flags=(1 << 2) if suppress_embeds else None,
            applied_tags=[_tag_id(tag) for tag in applied_tags]
            if applied_tags is not None
            else None,
            auto_archive_duration=auto_archive_duration,
            rate_limit_per_user=UNSET if slowmode_delay is None else slowmode_delay,
            reason=reason,
        )
        thread = self._bind_thread(data, http)
        message = _snapshot(Message.from_data, data["message"], http)
        message._channel = thread
        message._cache_guild(self.guild)
        return ThreadWithMessage(thread, message)

    def _tag_from_channel(self, data: dict[str, Any], name: str) -> ForumTag:
        """Pick a tag by name from a channel response; tag names are unique."""
        updated = _snapshot(Channel.from_data, data, self._http)
        self.available_tags = updated.available_tags
        tag = next((t for t in updated.available_tags if t.name == name), None)
        if tag is None:
            raise RuntimeError(f"The channel response has no tag named {name!r}")
        return tag

    async def create_tag(
        self,
        *,
        name: str,
        emoji: EmojiInput | None = None,
        moderated: bool = False,
        reason: str | None = None,
    ) -> ForumTag:
        """Add a tag to this forum or media channel.

        You need the `MANAGE_CHANNELS` permission. `available_tags` is updated
        in place.

        Args:
            name: The tag name, 1 to 50 characters, unique within the channel.
            emoji: A Unicode emoji or a custom emoji of this guild.
            moderated: Whether only thread moderators can apply the tag.
            reason: The reason shown in the audit log.

        Returns:
            The created tag.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client, or the
                response has no tag with this name.
            Forbidden: You lack the permission to manage this channel.
            HTTPException: Creating the tag failed, for example because the
                channel already has 20 tags.
        """
        data = await self._require_http().create_forum_tag(
            self.id,
            ForumTag(name=name, emoji=emoji, moderated=moderated).to_dict(),
            reason=reason,
        )
        return self._tag_from_channel(data, name)

    async def edit_tag(
        self,
        tag: ForumTag | int,
        /,
        *,
        name: str,
        emoji: EmojiInput | None = None,
        moderated: bool = False,
        reason: str | None = None,
    ) -> ForumTag:
        """Replace one of this forum's tags.

        Fluxer replaces the whole tag, so pass every field you want to keep;
        omitted fields reset to their defaults. You need the `MANAGE_CHANNELS`
        permission. `available_tags` is updated in place.

        Args:
            tag: The tag, or its ID.
            name: The tag name, 1 to 50 characters.
            emoji: A Unicode emoji or a custom emoji of this guild, or `None` for
                no emoji.
            moderated: Whether only thread moderators can apply the tag.
            reason: The reason shown in the audit log.

        Returns:
            The updated tag.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client, or the
                response has no tag with this name.
            Forbidden: You lack the permission to manage this channel.
            NotFound: The tag doesn't exist.
            HTTPException: Editing the tag failed.
        """
        payload = ForumTag(name=name, emoji=emoji, moderated=moderated).to_dict()
        data = await self._require_http().modify_forum_tag(
            self.id, _tag_id(tag), payload, reason=reason
        )
        return self._tag_from_channel(data, name)

    async def delete_tag(
        self, tag: ForumTag | int, /, *, reason: str | None = None
    ) -> None:
        """Delete one of this forum's tags. Posts stop listing it.

        You need the `MANAGE_CHANNELS` permission. `available_tags` is updated
        in place.

        Args:
            tag: The tag, or its ID.
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to manage this channel.
            NotFound: The tag doesn't exist.
            HTTPException: Deleting the tag failed.
        """
        data = await self._require_http().delete_forum_tag(
            self.id, _tag_id(tag), reason=reason
        )
        self.available_tags = _snapshot(
            Channel.from_data, data, self._http
        ).available_tags

    async def search_threads(
        self,
        *,
        name: str | None = None,
        tags: Sequence[ForumTag | int] | None = None,
        tag_setting: Literal["match_some", "match_all"] | None = None,
        archived: bool | None = None,
        sort_by: Literal[
            "last_message_time", "archive_time", "relevance", "creation_time"
        ]
        | None = None,
        sort_order: Literal["asc", "desc"] | None = None,
        limit: int | None = None,
        offset: int | None = None,
        before: Any | None = None,
        after: Any | None = None,
    ) -> ThreadSearchResult:
        """Search this channel's threads or forum posts by name and tag.

        Unlike the cache, this finds archived threads too. A caller who isn't a
        thread moderator only finds public threads and private threads they
        joined. This has no equivalent.

        Args:
            name: Text to match in thread names, at most 100 characters.
            tags: Forum tags (or tag IDs) to filter by, at most 20.
            tag_setting: Whether a post needs any (``match_some``) or every
                (``match_all``) tag. Defaults to `default_tag_setting`.
            archived: `True` for only archived threads, `False` for only active
                ones. Both by default.
            sort_by: The sort key. ``last_message_time`` by default.
            sort_order: ``desc`` (default) or ``asc``.
            limit: Threads per page, 1 to 25 (default 25).
            offset: Threads to skip, for paging (at most 9975).
            before: A thread, an object with an `id`, or an ID; only older
                threads match.
            after: A thread, an object with an `id`, or an ID; only newer
                threads match.

        Returns:
            One page of results. While Fluxer builds the thread index the
            result has `indexing=True`; retry after `retry_after` seconds.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't view this channel.
            HTTPException: The search failed.
        """
        http = self._require_http()
        data = await http.search_threads(
            self.id,
            name=name,
            tag_ids=[_tag_id(tag) for tag in tags] if tags is not None else None,
            tag_setting=tag_setting,
            archived=archived,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
            max_id=int(getattr(before, "id", before)) if before is not None else None,
            min_id=int(getattr(after, "id", after)) if after is not None else None,
        )
        if data.get("code") == "SEARCH_INDEX_NOT_READY":
            return ThreadSearchResult(
                indexing=True, retry_after=float(data.get("retry_after", 2))
            )
        members = {
            int(item["id"]): item
            for item in data.get("members", [])
            if item.get("id") is not None
        }
        threads = []
        for item in data.get("threads", []):
            thread = self._bind_thread(item, http)
            if thread.id in members:
                thread._me = self._own_thread_member(members[thread.id], thread.id)
            threads.append(thread)
        by_id = {thread.id: thread for thread in threads}
        first_messages = []
        for item in data.get("first_messages", []):
            message = _snapshot(Message.from_data, item, http)
            message._channel = by_id.get(message.channel_id)
            message._cache_guild(self.guild)
            first_messages.append(message)
        return ThreadSearchResult(
            threads=threads,
            has_more=bool(data.get("has_more", False)),
            total_results=int(data.get("total_results", len(threads))),
            first_messages=first_messages,
        )

    async def fetch_post_data(
        self, posts: Sequence[Any], /
    ) -> dict[int, ForumPostData]:
        """Fetch the creator and first message of up to 100 forum posts.

        This has no equivalent.

        Args:
            posts: Posts (threads) or post IDs in this forum or media channel.

        Returns:
            Post data keyed by post ID. An ID that isn't a post in this channel
            maps to empty post data.

        Raises:
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't view this channel.
            HTTPException: Fetching the post data failed.
        """
        http = self._require_http()
        data = await http.get_forum_post_data(
            self.id, [int(getattr(post, "id", post)) for post in posts]
        )
        result: dict[int, ForumPostData] = {}
        for post_id, item in (data.get("threads") or {}).items():
            owner = item.get("owner")
            first = item.get("first_message")
            message = None
            if isinstance(first, dict):
                message = _snapshot(Message.from_data, first, http)
                message._cache_guild(self.guild)
            result[int(post_id)] = ForumPostData(
                owner=GuildMember.from_data(owner, http, guild_id=self.guild_id)
                if isinstance(owner, dict)
                else None,
                first_message=message,
            )
        return result

    async def archived_threads(
        self,
        *,
        private: bool = False,
        joined: bool = False,
        limit: int | None = 100,
        before: Any | datetime | None = None,
    ) -> AsyncIterator[Channel]:
        """Iterate over this channel's archived threads, newest first.

        Fetches pages of up to 100 as needed. Private archived threads need a
        thread moderator; `joined=True` lists only the private threads the
        current user is in.

        Args:
            private: Whether to list private instead of public threads.
            joined: Whether to list only joined private threads. Needs
                `private`.
            limit: The most threads to yield, or `None` for every thread.
            before: A datetime, or an object with an `id` such as a thread. Only
                threads archived before it are listed.

        Yields:
            Each archived thread.

        Raises:
            ValueError: `joined` was set without `private`.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to list these threads.
            HTTPException: Fetching a page failed.
        """
        if joined and not private:
            raise ValueError("joined=True requires private=True")
        http = self._require_http()

        cursor: str | None = None
        if before is not None:
            if joined:
                cursor = str(
                    datetime_to_snowflake(before)
                    if isinstance(before, datetime)
                    else before.id
                )
            else:
                moment = (
                    before
                    if isinstance(before, datetime)
                    else snowflake_to_datetime(before.id)
                )
                cursor = moment.astimezone(timezone.utc).isoformat()

        if joined:
            endpoint = http.get_joined_private_archived_threads
        elif private:
            endpoint = http.get_private_archived_threads
        else:
            endpoint = http.get_public_archived_threads

        while limit is None or limit > 0:
            page = 100 if limit is None else max(2, min(100, limit))
            data = await endpoint(self.id, before=cursor, limit=page)
            threads = data.get("threads", [])
            members = {
                int(item["id"]): item
                for item in data.get("members", [])
                if item.get("id") is not None
            }
            for item in threads:
                thread = self._bind_thread(item, http)
                if thread.id in members:
                    thread._me = self._own_thread_member(members[thread.id], thread.id)
                yield thread
                if limit is not None:
                    limit -= 1
                    if limit <= 0:
                        return
            if not data.get("has_more") or not threads:
                return
            last = threads[-1]
            cursor = (
                str(last["id"])
                if joined
                else (last.get("thread_metadata") or {}).get("archive_timestamp")
            )
            if cursor is None:
                return

    async def join(self) -> None:
        """Join this thread.

        You need to be able to view the thread, and to be a thread moderator if
        it is locked.

        Raises:
            TypeError: This channel isn't a thread.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You can't join this thread.
            HTTPException: Joining failed.
        """
        await self._require_thread("be joined").join_thread(self.id)

    async def leave(self) -> None:
        """Leave this thread.

        Raises:
            TypeError: This channel isn't a thread.
            RuntimeError: The channel is not bound to an HTTP client.
            HTTPException: Leaving failed.
        """
        await self._require_thread("be left").leave_thread(self.id)

    async def add_user(self, user: Any, /) -> None:
        """Add a user to this thread.

        Needs `SEND_MESSAGES_IN_THREADS`; in a private thread that isn't
        invitable, you or the user must be a thread moderator.

        Args:
            user: The user, member or user ID to add.

        Raises:
            TypeError: This channel isn't a thread.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to add members.
            HTTPException: Adding the user failed.
        """
        http = self._require_thread("have members added")
        await http.add_thread_member(self.id, getattr(user, "id", user))

    async def remove_user(self, user: Any, /) -> None:
        """Remove a user from this thread.

        Needs a thread moderator, or the owner of a private thread.

        Args:
            user: The user, member or user ID to remove.

        Raises:
            TypeError: This channel isn't a thread.
            RuntimeError: The channel is not bound to an HTTP client.
            Forbidden: You lack the permission to remove members.
            HTTPException: Removing the user failed.
        """
        http = self._require_thread("have members removed")
        await http.remove_thread_member(self.id, getattr(user, "id", user))

    async def fetch_member(self, user_id: int, /) -> ThreadMember:
        """Fetch one member of this thread. Bots only.

        Args:
            user_id: The member's user ID.

        Returns:
            The thread membership.

        Raises:
            TypeError: This channel isn't a thread.
            RuntimeError: The channel is not bound to an HTTP client.
            NotFound: The user isn't in the thread, or you aren't a bot.
            HTTPException: Fetching the member failed.
        """
        http = self._require_thread("fetch members")
        data = await http.get_thread_member(self.id, user_id)
        return self._thread_member(data, self.id)

    async def fetch_members(self) -> list[ThreadMember]:
        """Fetch every member of this thread. Bots only.

        Fetches pages of 100 until the list is complete.

        Returns:
            The thread memberships in ascending user ID order.

        Raises:
            TypeError: This channel isn't a thread.
            RuntimeError: The channel is not bound to an HTTP client.
            NotFound: The thread doesn't exist, or you aren't a bot.
            HTTPException: Fetching a page failed.
        """
        http = self._require_thread("fetch members")
        result: list[ThreadMember] = []
        after: int | None = None
        while True:
            page = await http.get_thread_members(self.id, after=after, limit=100)
            result.extend(self._thread_member(item, self.id) for item in page)
            if len(page) < 100:
                return result
            after = result[-1].id

    async def connect(
        self,
        client: Client,
        *,
        self_mute: bool = False,
        self_deaf: bool = False,
    ) -> VoiceClient:
        """Join this voice channel.

        Same as `client.join_voice(channel.guild_id, channel.id, ...)`. Needs the
        `voice` extra (``pip install "fluxer.py[voice]"``).

        Args:
            client: The client whose voice connection to use.
            self_mute: Whether to join with your microphone muted.
            self_deaf: Whether to join deafened.

        Returns:
            The connected voice client.

        Raises:
            TypeError: This isn't a guild voice channel.
            ValueError: The channel has no guild ID.
        """
        if not self.is_voice_channel:
            raise TypeError(f"Cannot connect to a non-voice channel (type={self.type})")
        if self.guild_id is None:
            raise ValueError("Cannot connect to a voice channel without a guild_id")
        return await client.join_voice(
            self.guild_id, self.id, self_mute=self_mute, self_deaf=self_deaf
        )

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is a channel with the same ID."""
        return isinstance(other, Channel) and self.id == other.id

    def __hash__(self) -> int:
        """Return a hash of the channel ID."""
        return hash(self.id)


__all__ = ("Channel", "ChannelFollowerStats")
