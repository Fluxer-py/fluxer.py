"""The `GuildMember` model: a user's membership in one guild."""

from __future__ import annotations

from .._model_factory import _snapshot

from ..asset import Asset

from .._types import UNSET, UnsetType

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..file import File
    from ..http import HTTPClient
    from ..raw_models import RawPresenceUpdateEvent
    from .channel import Channel
    from .message import Message

from ..activity import CustomActivity
from ..enums import Status
from .presence import CustomStatus
from .user import User


@dataclass(slots=True)
class GuildMember:
    """A user's membership in a guild.

    This wraps a [User][fluxer.User] with guild-specific data such as the
    nickname, roles, join date and timeout. You get members from
    `Guild.get_member()`, `Guild.fetch_member()`, `Message.author` in guild
    channels and member events; don't create them yourself. `Member` is an
    alias of this class.

    A member can be used wherever a user is expected: account properties
    (`username`, `bot`, `avatar_url`, ...) and `send()`/`create_dm()` delegate
    to `user`, and a member compares and hashes equal to the user with the
    same ID. Guild-specific profile values use `guild_*` names, and
    `display_name`/`display_avatar` prefer the guild value.
    `str(member)` returns `display_name`.

    Attributes:
        user: The account the membership belongs to.
        nick: The nickname in this guild, or `None` when none is set.
        guild_avatar_hash: The hash of the guild-specific avatar, or `None`
            when none is set. Use `guild_avatar` for an [Asset][fluxer.Asset].
        guild_banner_hash: The hash of the guild-specific profile banner, or
            `None` when none is set.
        guild_accent_color: The guild profile accent colour as 24-bit RGB, or
            `None` when none is set.
        roles: The IDs of the member's roles (at most 250). The `@everyone`
            role is never listed.
        joined_at: When the member joined the guild, as an ISO 8601 string,
            or `None` if the payload didn't include it.
        guild_id: The ID of the guild this membership belongs to, or `None`
            if it wasn't known when the member was built.
        join_source_type: How the member joined, as a join source type
            number. Only filled by member search results; otherwise `None`.
        source_invite_code: The invite code the member joined with. Only
            filled by member search results; otherwise `None`.
        inviter_id: The ID of the user whose invite the member joined with.
            Only filled by member search results; otherwise `None`.
        mute: Whether the member is muted in voice. Also `True` while a
            communication timeout is active.
        deaf: Whether the member is deafened in voice.
        communication_disabled_until: When the member's communication
            timeout ends, as an ISO 8601 string, or `None` when they aren't
            timed out. The time can be in the past; the timeout is only active
            while it is in the future.
        profile_flags: The guild member profile flags (`1` shows the default
            avatar, `2` the default banner in this guild), or `None` when
            none are set.
        guild_mention_flags: The reply mention preference for this guild
            only, or `None` when the member has none here and the account
            preference (`mention_flags`) applies.
    """

    # The underlying user
    user: User

    # Guild-specific fields
    nick: str | None = None  # Guild nickname (overrides global_name)
    guild_avatar_hash: str | None = None
    guild_banner_hash: str | None = None
    guild_accent_color: int | None = None
    roles: list[int] = field(default_factory=list)  # Role IDs (as ints)
    joined_at: str | None = None  # ISO 8601 timestamp
    guild_id: int | None = None

    # Invite/join tracking
    join_source_type: int | None = None
    source_invite_code: str | None = None
    inviter_id: int | None = None

    # Voice state
    mute: bool = False
    deaf: bool = False

    # Moderation
    communication_disabled_until: str | None = None  # Timeout until (ISO 8601)

    # Back-reference (set after construction)
    profile_flags: int | None = None
    guild_mention_flags: int | None = None

    _http: HTTPClient | None = field(default=None, repr=False)

    # Presence, kept in private fields so member updates never reset it.
    _status: str = field(default="offline", repr=False, compare=False)
    _mobile: bool = field(default=False, repr=False, compare=False)
    _afk: bool = field(default=False, repr=False, compare=False)
    _custom_status: CustomStatus | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        guild_id: int | None = None,
    ) -> GuildMember:
        # Parse the nested user object
        """Build a member from a Fluxer guild member payload.

        Args:
            data: The guild member payload, including its nested `user` object.
            http: The HTTP client used for API calls on the member, or `None`.
            guild_id: The guild's ID, for payloads that don't include it.

        Returns:
            The parsed member.
        """
        user = User.from_data(data["user"], http)

        return cls(
            user=user,
            nick=data.get("nick"),
            guild_avatar_hash=data.get("avatar"),
            guild_banner_hash=data.get("banner"),
            guild_accent_color=data.get("accent_color"),
            roles=[int(role_id) for role_id in data.get("roles", [])],
            joined_at=data.get("joined_at"),
            join_source_type=data.get("join_source_type"),
            source_invite_code=data.get("source_invite_code"),
            inviter_id=int(data["inviter_id"]) if data.get("inviter_id") else None,
            mute=data.get("mute", False),
            deaf=data.get("deaf", False),
            communication_disabled_until=data.get("communication_disabled_until"),
            guild_id=guild_id
            or (int(data["guild_id"]) if data.get("guild_id") else None),
            profile_flags=data.get("profile_flags", None),
            guild_mention_flags=data.get("mention_flags", None),
            _http=http,
        )

    @property
    def id(self) -> int:
        """The member's user ID."""
        return self.user.id

    @property
    def status(self) -> Status:
        """The member's presence status.

        `Status.offline` until a presence update for the member arrives.
        """
        try:
            return Status(self._status)
        except ValueError:
            return Status.offline

    @property
    def raw_status(self) -> str:
        """The member's presence status as sent by Fluxer.

        One of ``"online"``, ``"idle"``, ``"dnd"`` or ``"offline"``.
        """
        return self._status

    @property
    def custom_status(self) -> CustomStatus | None:
        """The member's custom status, or `None` when none is published."""
        return self._custom_status

    @property
    def activities(self) -> tuple[CustomActivity, ...]:
        """The member's activities, as a tuple.

        Fluxer publishes custom statuses only, so this holds at most one
        `CustomActivity` built from the custom status, and is empty when the
        member has no custom status.
        """
        custom = self._custom_status
        if custom is None or (custom.text is None and custom.emoji_name is None):
            return ()
        return (CustomActivity(name=custom.text, type=4),)

    @property
    def activity(self) -> CustomActivity | None:
        """The member's custom status as a `CustomActivity`, or `None`.

        Fluxer has no other activity types, so this is the first (and only)
        item of `activities`.
        """
        activities = self.activities
        return activities[0] if activities else None

    def is_on_mobile(self) -> bool:
        """Return whether the member's status comes from a mobile session.

        Returns:
            The `mobile` flag of the member's last presence update; `False` until
            one arrives.
        """
        return self._mobile

    def is_afk(self) -> bool:
        """Return whether every one of the member's sessions is away.

        Returns:
            The `afk` flag of the member's last presence update; `False` until
            one arrives.
        """
        return self._afk

    def _presence_update(self, raw: RawPresenceUpdateEvent) -> None:
        self._status = raw.raw_status
        self._mobile = raw.mobile
        self._afk = raw.afk
        self._custom_status = raw.custom_status

    @property
    def display_name(self) -> str:
        """The name to show for this member: the nickname, else `User.display_name`."""
        return self.nick or self.user.display_name

    @property
    def display_avatar(self) -> Asset:
        """The avatar shown for this member in the guild.

        The guild avatar if set, else the account avatar, else the default
        avatar.
        """
        return self.guild_avatar or self.user.display_avatar

    @property
    def display_avatar_url(self) -> str:
        """The URL of `display_avatar`."""
        return self.display_avatar.url

    @property
    def mention(self) -> str:
        """The string that mentions this member, such as ``<@123>``."""
        return f"<@{self.user.id}>"

    @property
    def guild_avatar(self) -> Asset | None:
        """The member's guild-specific avatar, or `None` when none is set."""
        if self.guild_avatar_hash:
            return Asset._from_guild_member_avatar(
                self._http, self.guild_id, self.user.id, self.guild_avatar_hash
            )
        return None

    @property
    def guild_avatar_url(self) -> str | None:
        """The URL of `guild_avatar`, or `None` when none is set."""
        avatar = self.guild_avatar
        return avatar.url if avatar else None

    @property
    def guild_banner(self) -> Asset | None:
        """The member's guild-specific profile banner, or `None` when none is set."""
        if self.guild_banner_hash:
            return Asset._from_guild_member_banner(
                self._http, self.guild_id, self.user.id, self.guild_banner_hash
            )
        return None

    @property
    def guild_banner_url(self) -> str | None:
        """The URL of `guild_banner`, or `None` when none is set."""
        banner = self.guild_banner
        return banner.url if banner else None

    # -- User delegation: lets a member stand in for its User --

    @property
    def username(self) -> str:
        """The account username. Same as `User.username`."""
        return self.user.username

    @property
    def discriminator(self) -> str | None:
        """The account discriminator. Same as `User.discriminator`."""
        return self.user.discriminator

    @property
    def global_name(self) -> str | None:
        """The account display name. Same as `User.global_name`."""
        return self.user.global_name

    @property
    def avatar_hash(self) -> str | None:
        """The account avatar hash. The guild avatar hash is `guild_avatar_hash`."""
        return self.user.avatar_hash

    @property
    def avatar_color(self) -> int | None:
        """The 24-bit RGB colour taken from the account avatar, or `None`."""
        return self.user.avatar_color

    @property
    def banner_hash(self) -> str | None:
        """The account banner hash. The guild banner hash is `guild_banner_hash`."""
        return self.user.banner_hash

    @property
    def banner_color(self) -> int | None:
        """The 24-bit RGB colour taken from the account banner, or `None`."""
        return self.user.banner_color

    @property
    def accent_color(self) -> int | None:
        """The account accent colour. The guild value is `guild_accent_color`."""
        return self.user.accent_color

    @property
    def mention_flags(self) -> int | None:
        """The account-level reply mention preference.

        The guild-only preference is `guild_mention_flags`.
        """
        return self.user.mention_flags

    @property
    def bot(self) -> bool:
        """Whether the account is a bot."""
        return self.user.bot

    @property
    def system(self) -> bool:
        """Whether the account is a Fluxer system account."""
        return self.user.system

    @property
    def flags(self) -> int:
        """The account's public user flags as an integer bit mask."""
        return self.user.flags

    @property
    def bio(self) -> str | None:
        """The account biography, or `None`."""
        return self.user.bio

    @property
    def pronouns(self) -> str | None:
        """The account pronouns, or `None`."""
        return self.user.pronouns

    @property
    def created_at(self) -> datetime:
        """When the account was created, in UTC."""
        return self.user.created_at

    @property
    def avatar(self) -> Asset | None:
        """The account avatar, or `None`. The guild avatar is `guild_avatar`."""
        return self.user.avatar

    @property
    def default_avatar(self) -> Asset:
        """The default avatar Fluxer shows for the account."""
        return self.user.default_avatar

    @property
    def banner(self) -> Asset | None:
        """The account banner, or `None`. The guild banner is `guild_banner`."""
        return self.user.banner

    @property
    def avatar_url(self) -> str | None:
        """The URL of the account avatar, or `None` when it is the default.

        Use `display_avatar_url` to prefer the guild avatar.
        """
        return self.user.avatar_url

    @property
    def default_avatar_url(self) -> str:
        """The URL of `default_avatar`."""
        return self.user.default_avatar_url

    @property
    def banner_url(self) -> str | None:
        """The URL of the account banner, or `None` when there is none."""
        return self.user.banner_url

    async def create_dm(self) -> Channel:
        """Open a DM channel with this member's account.

        Same as `User.create_dm()`.

        Returns:
            The DM channel.

        Raises:
            RuntimeError: The user is not bound to an HTTP client.
            Forbidden: You can't open a DM with this user.
            HTTPException: Opening the DM failed.
        """
        return await self.user.create_dm()

    async def send(
        self,
        content: str | None = None,
        *,
        embed: Any | None = None,
        embeds: list[Any] | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        **kwargs: Any,
    ) -> Message:
        """Send a direct message to this member's account.

        Same as `User.send()`.

        Args:
            content: The message text.
            embed: A single embed to include.
            embeds: A list of embeds to include.
            file: A single file to attach.
            files: A list of files to attach.
            **kwargs: Other keyword arguments accepted by `Channel.send()`.

        Returns:
            The message that was sent.

        Raises:
            RuntimeError: The user is not bound to an HTTP client.
            Forbidden: You can't message this user.
            HTTPException: Opening the DM or sending the message failed.
        """
        return await self.user.send(
            content, embed=embed, embeds=embeds, file=file, files=files, **kwargs
        )

    # -- Role Management Methods --
    async def add_role(self, role_id: int, *, reason: str | None = None) -> None:
        """Give this member a role.

        You need the `MANAGE_ROLES` permission and a higher role than the one you
        add, unless you own the guild. On success the role ID is appended to
        `roles`.

        Args:
            role_id: The ID of the role to add.
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The member has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to add this role.
            NotFound: The member or role doesn't exist.
            HTTPException: Adding the role failed, for example because it is the
                `@everyone` role.
        """
        if not self._http:
            raise RuntimeError("Cannot add role without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot add role without guild_id")

        await self._http.add_guild_member_role(
            self.guild_id, self.user.id, role_id, reason=reason
        )
        # Update local role list
        if role_id not in self.roles:
            self.roles.append(role_id)

    async def remove_role(self, role_id: int, *, reason: str | None = None) -> None:
        """Take a role away from this member.

        You need the `MANAGE_ROLES` permission and a higher role than the one you
        remove, unless you own the guild. On success the role ID is removed from
        `roles`.

        Args:
            role_id: The ID of the role to remove.
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The member has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to remove this role.
            NotFound: The member or role doesn't exist.
            HTTPException: Removing the role failed.
        """
        if not self._http:
            raise RuntimeError("Cannot remove role without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot remove role without guild_id")

        await self._http.remove_guild_member_role(
            self.guild_id, self.user.id, role_id, reason=reason
        )
        # Update local role list
        if role_id in self.roles:
            self.roles.remove(role_id)

    def has_role(self, role_id: int) -> bool:
        """Return whether this member has a role.

        Checks the cached `roles` list; no request is made.

        Args:
            role_id: The ID of the role to look for.

        Returns:
            `True` if `role_id` is in `roles`.
        """
        return role_id in self.roles

    # -- Moderation Methods --
    async def kick(self, *, reason: str | None = None) -> None:
        """Remove this member from the guild.

        You need the `KICK_MEMBERS` permission and a higher role than the member.
        They can rejoin with a new invite.

        Args:
            reason: The reason shown in the audit log.

        Raises:
            RuntimeError: The member has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to kick this member.
            NotFound: The member isn't in the guild, or is you or the owner.
            HTTPException: Kicking the member failed.
        """
        if not self._http:
            raise RuntimeError("Cannot kick member without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot kick member without guild_id")

        await self._http.kick_guild_member(self.guild_id, self.user.id, reason=reason)

    async def ban(
        self,
        *,
        delete_message_days: int = 0,
        delete_message_seconds: int = 0,
        reason: str | None = None,
    ) -> None:
        """Ban this member from the guild.

        You need the `BAN_MEMBERS` permission and your highest role must be above
        the member's. Fluxer also removes the member from the guild.

        Args:
            delete_message_days: How many days of the member's guild messages to
                delete (0 to 7). Ignored by Fluxer when `delete_message_seconds`
                is set.
            delete_message_seconds: How many seconds of the member's guild
                messages to delete (0 to 604800).
            reason: The reason shown in the audit log and stored on the ban.

        Raises:
            RuntimeError: The member has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to ban this member.
            NotFound: The user doesn't exist, or is you.
            HTTPException: Banning the member failed.

        Note:
            This always creates a permanent ban. Use `Guild.ban()` for a
            temporary ban.
        """
        if not self._http:
            raise RuntimeError("Cannot ban member without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot ban member without guild_id")

        await self._http.ban_guild_member(
            self.guild_id,
            self.user.id,
            delete_message_days=delete_message_days,
            delete_message_seconds=delete_message_seconds,
            reason=reason,
        )

    async def timeout(
        self, *, until: str | None = None, reason: str | None = None
    ) -> "GuildMember":
        """Time out this member, or end their timeout.

        A timed-out member can't send messages, react or speak in voice until the
        timeout ends. You need the `MODERATE_MEMBERS` permission and a higher role
        than the member, and you can't time out a member with `ADMINISTRATOR`.
        On success `communication_disabled_until` is updated in place.

        Args:
            until: When the timeout ends, as an ISO 8601 timestamp string. Pass
                `None` (or a past time) to end an active timeout.
            reason: The reason shown in the audit log.

        Returns:
            This member.

        Raises:
            RuntimeError: The member has no HTTP client or guild ID attached.
            Forbidden: You lack the permission to time out this member.
            NotFound: The member isn't in the guild.
            HTTPException: The request failed, for example because `until` is
                more than 365 days ahead.
        """
        if not self._http:
            raise RuntimeError("Cannot timeout member without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot timeout member without guild_id")

        data = await self._http.timeout_guild_member(
            self.guild_id, self.user.id, until=until, reason=reason
        )
        # Update the local timeout field
        self.communication_disabled_until = data.get("communication_disabled_until")
        return self

    async def edit(
        self,
        *,
        nick: str | None | UnsetType = UNSET,
        roles: list[int | str] | None = None,
        mute: bool | None = None,
        deaf: bool | None = None,
        channel_id: int | None | UnsetType = UNSET,
        communication_disabled_until: str | None | UnsetType = UNSET,
        reason: str | None = None,
    ) -> "GuildMember":
        """Edit this member.

        Only the arguments you pass are changed. Each change needs its own
        permission and, except for `roles`, a higher role than the member: `nick`
        needs `MANAGE_NICKNAMES`, `roles` needs `MANAGE_ROLES`, a timeout needs
        `MODERATE_MEMBERS`, `mute` needs `MUTE_MEMBERS`, `deaf` needs
        `DEAFEN_MEMBERS` and `channel_id` needs `MOVE_MEMBERS`. The guild owner
        skips these checks.

        This member is not updated; the returned member is an independent copy
        that the cache replaces when the gateway update arrives.

        Args:
            nick: The new nickname, or `None` to clear it.
            roles: The member's complete new role list, as IDs. Roles left out are
                removed.
            mute: Whether the member is muted in voice.
            deaf: Whether the member is deafened in voice.
            channel_id: The voice channel to move the member into, or `None` to
                disconnect them from voice.
            communication_disabled_until: When the member's timeout ends, as an
                ISO 8601 string, or `None` to end it.
            reason: The reason shown in the audit log.

        Returns:
            The updated member.

        Raises:
            RuntimeError: The member has no HTTP client or guild ID attached.
            Forbidden: You lack a permission or role needed for one of the
                changes.
            NotFound: The member isn't in the guild.
            HTTPException: Editing the member failed, for example because they
                aren't in voice when moving them.
        """
        if not self._http:
            raise RuntimeError("Cannot edit member without HTTPClient")
        if not self.guild_id:
            raise RuntimeError("Cannot edit member without guild_id")

        data = await self._http.modify_guild_member(
            self.guild_id,
            self.user.id,
            nick=nick,
            roles=roles,
            mute=mute,
            deaf=deaf,
            channel_id=channel_id,
            communication_disabled_until=communication_disabled_until,
            reason=reason,
        )
        updated = _snapshot(
            GuildMember.from_data,
            {"user": {"id": str(self.user.id)}, **data},
            self._http,
            guild_id=self.guild_id,
        )
        if "user" not in data:
            updated.user = deepcopy(self.user, {id(self._http): self._http})
        return updated

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is a member or user with the same ID."""
        if isinstance(other, (GuildMember, User)):
            return self.id == other.id
        return NotImplemented

    def __hash__(self) -> int:
        """Return a hash of the user ID, the same as the matching `User`."""
        return hash(self.id)

    def __str__(self) -> str:
        """Return `display_name`."""
        return self.display_name


__all__ = ("GuildMember",)
