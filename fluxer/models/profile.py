"""User profile models returned by `Client.fetch_user_profile()`.

`UserProfile` is the full profile; `GuildMemberProfile` and `MutualGuild` are
parts of it.
"""

from __future__ import annotations

from ..asset import Asset

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..fluxer_models import UserConnection
from .user import User
from .member import GuildMember

if TYPE_CHECKING:
    from ..http import HTTPClient


@dataclass(slots=True)
class GuildMemberProfile:
    """A user's profile customisation in one guild.

    You get this from `UserProfile.guild_member_profile` when the profile was
    fetched with a guild.

    Attributes:
        bio: The guild-specific biography, or `None`.
        pronouns: The guild-specific pronouns, or `None`.
        banner_hash: The hash of the guild-specific banner image, or `None`.
        accent_color: The guild-specific accent colour as a 24-bit RGB integer,
            or `None`.
    """

    bio: str | None = None
    pronouns: str | None = None
    banner_hash: str | None = None
    accent_color: int | None = None
    _http: HTTPClient | None = field(default=None, repr=False, compare=False)
    _guild_id: int | None = field(default=None, repr=False, compare=False)
    _user_id: int | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        guild_id: int | None = None,
        user_id: int | None = None,
    ) -> GuildMemberProfile:
        """Build a guild member profile from a Fluxer guild member profile object.

        Args:
            data: The guild member profile object.
            http: HTTP client used to build asset URLs.
            guild_id: The ID of the guild the profile belongs to.
            user_id: The ID of the user the profile belongs to.

        Returns:
            The parsed profile.
        """
        return cls(
            bio=data.get("bio"),
            pronouns=data.get("pronouns"),
            banner_hash=data.get("banner"),
            accent_color=data.get("accent_color"),
            _http=http,
            _guild_id=guild_id,
            _user_id=user_id,
        )

    @property
    def banner(self) -> Asset | None:
        """The guild-specific banner.

        `None` when no banner is set or the guild or user ID is unknown.
        """
        if not self.banner_hash or self._guild_id is None or self._user_id is None:
            return None
        return Asset._from_guild_member_banner(
            self._http, self._guild_id, self._user_id, self.banner_hash
        )

    @property
    def banner_url(self) -> str | None:
        """The URL of the guild-specific banner, or `None` when `banner` is `None`."""
        banner = self.banner
        return banner.url if banner else None


@dataclass(slots=True)
class MutualGuild:
    """A guild that both you and the profile's user are members of.

    You get these from `UserProfile.mutual_guilds`.

    Attributes:
        id: The ID of the guild.
        nick: The profile user's nickname in that guild, or `None`.
    """

    id: int
    nick: str | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> MutualGuild:
        """Build a mutual guild from a Fluxer mutual guild object.

        Args:
            data: The mutual guild object.

        Returns:
            The parsed mutual guild.
        """
        return cls(id=int(data["id"]), nick=data.get("nick"))


@dataclass(slots=True)
class UserProfile:
    """A Fluxer user's full profile.

    You get this from `Client.fetch_user_profile()`; it holds profile data that
    plain user objects don't carry. Profile privacy can hide fields: when it
    restricts you, `profile_limited` is `True` and `bio` and `pronouns` are
    `None`. `str(profile)` gives the user's display name.

    Attributes:
        user: The user the profile belongs to.
        bio: The account-wide biography, or `None` when none is set or it is
            hidden from you.
        pronouns: The account-wide pronouns, or `None` when none are set or
            they are hidden from you.
        banner_hash: The hash of the profile banner image, or `None`.
        banner_color: The 24-bit RGB colour Fluxer took from the banner, or
            `None`.
        accent_color: The profile accent colour as a 24-bit RGB integer, or
            `None`.
        premium_type: The user's premium type: `0` none, `1` subscription,
            `2` lifetime. `None` when the profile is restricted or the user
            hides it.
        premium_since: When the user's premium started, as an ISO 8601
            string. `None` when unknown or hidden.
        premium_lifetime_sequence: The user's lifetime premium sequence
            number, or `None` when they have none or hide it.
        guild_member: The user's membership in the guild the profile was
            fetched with, or `None` when no guild was given or you don't both
            belong to it.
        guild_member_profile: The user's profile in that guild, under the same
            conditions as `guild_member`.
        timezone_offset: The user's timezone offset from UTC in minutes, or
            `None` when it is unset or hidden from you.
        profile_limited: `True` when profile privacy restricts what you see,
            otherwise `None`.
        mutual_friends: Your mutual friends with the user, or `None` when they
            weren't requested.
        mutual_guilds: The guilds you and the user share, or `None` when they
            weren't requested.
        connected_accounts: The user's verified connections you are allowed to
            see.
        raw_data: The full profile payload, which tells a field Fluxer left out
            apart from an explicit `null`. Hidden from `repr()`.
    """

    # The basic user object
    user: User

    # Profile information
    bio: str | None = None
    pronouns: str | None = None
    banner_hash: str | None = None
    banner_color: int | None = None
    accent_color: int | None = None

    # Premium information
    premium_type: int | None = None
    premium_since: str | None = None  # ISO 8601 timestamp
    premium_lifetime_sequence: int | None = None

    guild_member: GuildMember | None = None
    guild_member_profile: GuildMemberProfile | None = None
    timezone_offset: int | None = None
    profile_limited: bool | None = None
    mutual_friends: list[User] | None = None
    mutual_guilds: list[MutualGuild] | None = None
    connected_accounts: list[UserConnection] = field(default_factory=list)

    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    # Back-reference (set after construction)
    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        guild_id: int | None = None,
    ) -> UserProfile:
        """Build a user profile from a Fluxer full user profile object.

        Args:
            data: The full user profile object.
            http: HTTP client bound to the nested models.
            guild_id: The ID of the guild the profile was fetched with, used
                for `guild_member` and `guild_member_profile`.

        Returns:
            The parsed profile.
        """
        # Parse the nested user object
        user = User.from_data(data["user"], http)

        # Get the user_profile section
        profile_data = data.get("user_profile", {})

        return cls(
            user=user,
            bio=profile_data.get("bio"),
            pronouns=profile_data.get("pronouns"),
            banner_hash=profile_data.get("banner"),
            banner_color=profile_data.get("banner_color"),
            accent_color=profile_data.get("accent_color"),
            premium_type=data.get("premium_type"),
            premium_since=data.get("premium_since"),
            premium_lifetime_sequence=data.get("premium_lifetime_sequence"),
            guild_member=GuildMember.from_data(
                {"user": data["user"], **data["guild_member"]}, http, guild_id=guild_id
            )
            if data.get("guild_member") is not None
            else None,
            guild_member_profile=GuildMemberProfile.from_data(
                data["guild_member_profile"],
                http,
                guild_id=guild_id,
                user_id=user.id,
            )
            if isinstance(data.get("guild_member_profile"), dict)
            else None,
            timezone_offset=data.get("timezone_offset"),
            profile_limited=data.get("profile_limited"),
            mutual_friends=[
                User.from_data(user, http) for user in data["mutual_friends"]
            ]
            if data.get("mutual_friends") is not None
            else None,
            mutual_guilds=[
                MutualGuild.from_data(item) for item in data["mutual_guilds"]
            ]
            if data.get("mutual_guilds") is not None
            else None,
            connected_accounts=[
                UserConnection.from_data(item, http)
                for item in data.get("connected_accounts", [])
            ],
            raw_data=dict(data),
            _http=http,
        )

    @property
    def banner(self) -> Asset | None:
        """The profile banner, or `None` when none is set."""
        if self.banner_hash:
            return Asset._from_banner(self._http, self.user.id, self.banner_hash)
        return None

    @property
    def banner_url(self) -> str | None:
        """The URL of the profile banner, or `None` when none is set."""
        banner = self.banner
        return banner.url if banner else None

    @property
    def is_premium(self) -> bool:
        """Whether the user has premium, as far as `premium_type` shows.

        `False` when the premium type is hidden from you.
        """
        return self.premium_type is not None and self.premium_type > 0

    def __str__(self) -> str:
        """Return the user's display name.

        Returns:
            The user's display name.
        """
        return self.user.display_name


__all__ = ("GuildMemberProfile", "MutualGuild", "UserProfile")
