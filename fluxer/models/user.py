"""The `User` model for Fluxer accounts and its `PendingBulkMessageDeletion` helper."""

from __future__ import annotations

from .._model_factory import _snapshot

from ..asset import Asset

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..utils import snowflake_to_datetime
from .._collections import _WeakRefable

if TYPE_CHECKING:
    from ..file import File
    from ..http import HTTPClient
    from .channel import Channel
    from .message import Message


@dataclass(slots=True)
class PendingBulkMessageDeletion:
    """A scheduled deletion of all of the current account's messages.

    Only appears on the current account's own `User` object, as
    `User.pending_bulk_message_deletion`.

    Attributes:
        scheduled_at: When the deletion runs, as an ISO 8601 timestamp string.
        channel_count: The number of channels with messages to delete, counted
            when the deletion was scheduled.
        message_count: The number of messages to delete, counted when the
            deletion was scheduled.
    """

    scheduled_at: str
    channel_count: int = 0
    message_count: int = 0

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> PendingBulkMessageDeletion:
        """Build a pending deletion from its payload.

        Args:
            data: The pending bulk message deletion payload.

        Returns:
            The parsed pending deletion.
        """
        return cls(
            scheduled_at=data.get("scheduled_at", ""),
            channel_count=data.get("channel_count", 0),
            message_count=data.get("message_count", 0),
        )


@dataclass(slots=True)
class User(_WeakRefable):
    """A Fluxer account.

    Other accounts appear as partial users inside messages, members,
    relationships and so on; those carry only the public fields (`id` to
    `flags`, plus `system` and `mention_flags`). The current account's own
    object (`Client.user`) also fills the private fields such as `email`,
    `verified` and the `premium_*` fields. A private field that the payload
    didn't include is `None`; check `raw_data` to tell an absent field from
    an explicit `null`.

    You get users from `Client.fetch_user()`, `Message.author` and similar;
    don't create them yourself. Users compare equal and hash by ID, and a
    user compares equal to a `GuildMember` with the same ID.
    `str(user)` returns `display_name`.

    Attributes:
        id: The user ID.
        username: The username (1 to 32 ASCII letters, digits or
            underscores). Empty for an ID-only reference that hasn't been
            resolved from the cache.
        discriminator: The discriminator, four digits with leading zeroes,
            or `None` if the payload didn't include it.
        global_name: The display name, or `None` when none is set.
        avatar_hash: The avatar hash, or `None` when the user has no avatar.
            Animated avatar hashes start with `a_`. Use `avatar` for an
            [Asset][fluxer.Asset].
        avatar_color: The 24-bit RGB colour taken from the avatar, or `None`.
        bot: Whether the account is a bot.
        flags: The public user flags as an integer bit mask.
        bio: The profile biography, or `None` when none is set or not
            included.
        banner_hash: The profile banner hash, or `None` when the user has no
            banner or it wasn't included. Use `banner` for an
            [Asset][fluxer.Asset].
        banner_color: The 24-bit RGB colour taken from the banner, or `None`.
        system: Whether the account is a Fluxer system account.
        mention_flags: The reply mention preference (`0` no preference, `1`
            prefer mention, `2` prefer no mention), or `None` when there is
            none.
        pronouns: The profile pronouns, or `None`.
        accent_color: The profile accent colour as 24-bit RGB, or `None`.
        is_staff: Whether the account has the staff flag, even when it is
            hidden from `flags`. Current account only.
        email_bounced: Whether mail to the email address bounced. Current
            account only.
        has_verified_phone: Deprecated by Fluxer and always `False` when
            present. Current account only.
        mfa_enabled: Whether any authenticator is set up. Current account
            only.
        verified: Whether the email address is confirmed. Current account
            only.
        premium_will_cancel: Whether the premium subscription cancels at the
            end of the period. Current account only.
        premium_discriminator: Whether the discriminator was picked with
            premium. Current account only.
        nsfw_allowed: Whether the account can see age-restricted content.
            Current account only.
        has_dismissed_premium_onboarding: Whether premium onboarding was
            dismissed. Current account only.
        has_ever_purchased: Whether the account has bought anything. Current
            account only.
        has_unread_gift_inventory: Whether the gift inventory has unread
            items. Current account only.
        age_verified_adult: Whether adult age verification is complete, or
            `None` when the payload doesn't include it.
        force_inbound_phone_verification: A debugging switch that forces the
            inbound phone verification flow, or `None` when the payload
            doesn't include it.
        email: The account email address, or `None`. Current account only.
        phone: The phone number field. Fluxer does not expose it, so this is
            `None`.
        timezone: The IANA timezone name, or `None`.
        premium_since: When premium started, as an ISO 8601 string, or
            `None` while premium is not active.
        premium_until: When the current premium period ends, as an ISO 8601
            string, or `None`.
        premium_billing_cycle: The premium billing cycle, or `None`.
        premium_grace_ends_at: When premium access ends after
            `premium_until` passes, as an ISO 8601 string, or `None`.
        password_last_changed_at: When the password last changed, as an
            ISO 8601 string, or `None`.
        last_voice_activity_sharing_change_at: When voice activity sharing
            last changed for all friends, as an ISO 8601 string, or `None`.
        terms_agreed_at: When the account last accepted the terms, as an
            ISO 8601 string, or `None`.
        privacy_agreed_at: When the account was last shown the current
            privacy policy, as an ISO 8601 string, or `None`.
        premium_type: The premium type (`0` while premium is not active), or
            `None` when not included.
        premium_lifetime_sequence: The lifetime premium sequence number, or
            `None`.
        timezone_privacy_flags: The profile field privacy flags applied to
            `timezone`, or `None`.
        unread_gift_inventory_count: The number of unread gift inventory
            items, or `None` when not included.
        acls: The Admin API access entries; empty for most accounts.
        traits: The account traits, sorted.
        required_actions: Deprecated by Fluxer and always empty.
        authenticator_types: The authenticator types set up for the account.
        pending_bulk_message_deletion: The scheduled deletion of all the
            account's messages, or `None` when none is pending.
        premium_badge_hidden: Deprecated by Fluxer. Whether the premium badge
            is hidden from the profile.
        premium_badge_masked: Whether a lifetime badge shows as a
            subscription badge.
        premium_badge_timestamp_hidden: Whether the premium start date is
            hidden from the profile.
        premium_badge_sequence_hidden: Deprecated by Fluxer. Whether the
            lifetime sequence number is hidden from the profile.
        premium_purchase_disabled: Whether buying premium is turned off for
            the account.
        premium_enabled_override: Whether an admin override grants premium.
        premium_perks_disabled: Whether premium is suspended for the account.
        raw_data: The payload the user was built from, including fields
            fluxer.py doesn't model. Not shown in `repr()`.
    """

    # Core identity fields (available everywhere)
    id: int
    username: str = ""
    discriminator: str | None = None
    global_name: str | None = None  # Display name/nickname
    avatar_hash: str | None = None
    avatar_color: int | None = None
    bot: bool = False
    flags: int = 0

    # Additional profile fields (may not be available for all users)
    bio: str | None = None  # User bio/about me
    banner_hash: str | None = None  # Banner image hash
    banner_color: int | None = None  # Banner color (integer)

    # Back-reference (set after construction)
    system: bool = False
    mention_flags: int | None = None
    pronouns: str | None = None
    accent_color: int | None = None
    is_staff: bool | None = None
    email_bounced: bool | None = None
    has_verified_phone: bool | None = None
    mfa_enabled: bool | None = None
    verified: bool | None = None
    premium_will_cancel: bool | None = None
    premium_discriminator: bool | None = None
    nsfw_allowed: bool | None = None
    has_dismissed_premium_onboarding: bool | None = None
    has_ever_purchased: bool | None = None
    has_unread_gift_inventory: bool | None = None
    age_verified_adult: bool | None = None
    force_inbound_phone_verification: bool | None = None
    email: str | None = None
    phone: str | None = None
    timezone: str | None = None
    premium_since: str | None = None
    premium_until: str | None = None
    premium_billing_cycle: str | None = None
    premium_grace_ends_at: str | None = None
    password_last_changed_at: str | None = None
    last_voice_activity_sharing_change_at: str | None = None
    terms_agreed_at: str | None = None
    privacy_agreed_at: str | None = None
    premium_type: int | None = None
    premium_lifetime_sequence: int | None = None
    timezone_privacy_flags: int | None = None
    unread_gift_inventory_count: int | None = None
    acls: list[str] = field(default_factory=list)
    traits: list[str] = field(default_factory=list)
    required_actions: list[str] = field(default_factory=list)
    authenticator_types: list[int] = field(default_factory=list)
    pending_bulk_message_deletion: PendingBulkMessageDeletion | None = None

    _http: HTTPClient | None = field(default=None, repr=False)

    premium_badge_hidden: bool | None = None
    premium_badge_masked: bool | None = None
    premium_badge_timestamp_hidden: bool | None = None
    premium_badge_sequence_hidden: bool | None = None
    premium_purchase_disabled: bool | None = None
    premium_enabled_override: bool | None = None
    premium_perks_disabled: bool | None = None

    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any], http: HTTPClient | None = None) -> User:
        """Build a user from a Fluxer user payload.

        Args:
            data: The partial or full user payload.
            http: The HTTP client used for API calls on the user, or `None`.

        Returns:
            The parsed user.
        """
        return cls(
            id=int(data["id"]),
            username=data.get("username", ""),
            discriminator=data.get("discriminator"),
            global_name=data.get("global_name"),
            avatar_hash=data.get("avatar"),
            avatar_color=data.get("avatar_color"),
            bot=data.get("bot", False),
            flags=data.get("flags", 0),
            bio=data.get("bio"),
            banner_hash=data.get("banner"),
            banner_color=data.get("banner_color"),
            system=data.get("system", False),
            mention_flags=data.get("mention_flags", None),
            pronouns=data.get("pronouns", None),
            accent_color=data.get("accent_color", None),
            is_staff=data.get("is_staff", None),
            email_bounced=data.get("email_bounced", None),
            has_verified_phone=data.get("has_verified_phone", None),
            mfa_enabled=data.get("mfa_enabled", None),
            verified=data.get("verified", None),
            premium_will_cancel=data.get("premium_will_cancel", None),
            premium_discriminator=data.get("premium_discriminator", None),
            nsfw_allowed=data.get("nsfw_allowed", None),
            has_dismissed_premium_onboarding=data.get(
                "has_dismissed_premium_onboarding", None
            ),
            has_ever_purchased=data.get("has_ever_purchased", None),
            has_unread_gift_inventory=data.get("has_unread_gift_inventory", None),
            age_verified_adult=data.get("age_verified_adult", None),
            force_inbound_phone_verification=data.get(
                "force_inbound_phone_verification", None
            ),
            email=data.get("email", None),
            phone=data.get("phone", None),
            timezone=data.get("timezone", None),
            premium_since=data.get("premium_since", None),
            premium_until=data.get("premium_until", None),
            premium_billing_cycle=data.get("premium_billing_cycle", None),
            premium_grace_ends_at=data.get("premium_grace_ends_at", None),
            password_last_changed_at=data.get("password_last_changed_at", None),
            last_voice_activity_sharing_change_at=data.get(
                "last_voice_activity_sharing_change_at", None
            ),
            terms_agreed_at=data.get("terms_agreed_at", None),
            privacy_agreed_at=data.get("privacy_agreed_at", None),
            premium_type=data.get("premium_type", None),
            premium_lifetime_sequence=data.get("premium_lifetime_sequence", None),
            timezone_privacy_flags=data.get("timezone_privacy_flags", None),
            unread_gift_inventory_count=data.get("unread_gift_inventory_count", None),
            acls=list(data.get("acls", [])),
            traits=list(data.get("traits", [])),
            required_actions=list(data.get("required_actions", [])),
            authenticator_types=list(data.get("authenticator_types", [])),
            pending_bulk_message_deletion=PendingBulkMessageDeletion.from_data(
                data["pending_bulk_message_deletion"]
            )
            if isinstance(data.get("pending_bulk_message_deletion"), dict)
            else None,
            premium_badge_hidden=data.get("premium_badge_hidden"),
            premium_badge_masked=data.get("premium_badge_masked"),
            premium_badge_timestamp_hidden=data.get("premium_badge_timestamp_hidden"),
            premium_badge_sequence_hidden=data.get("premium_badge_sequence_hidden"),
            premium_purchase_disabled=data.get("premium_purchase_disabled"),
            premium_enabled_override=data.get("premium_enabled_override"),
            premium_perks_disabled=data.get("premium_perks_disabled"),
            raw_data=dict(data),
            _http=http,
        )

    @property
    def created_at(self) -> datetime:
        """When the account was created, in UTC, derived from its ID."""
        return snowflake_to_datetime(self.id)

    @property
    def display_name(self) -> str:
        """The name to show for this user: `global_name` if set, else `username`."""
        return self.global_name or self.username

    @property
    def mention(self) -> str:
        """The string that mentions this user, such as ``<@123>``."""
        return f"<@{self.id}>"

    @property
    def avatar(self) -> Asset | None:
        """The user's avatar, or `None` when they use the default avatar."""
        if self.avatar_hash:
            return Asset._from_avatar(self._http, self.id, self.avatar_hash)
        return None

    @property
    def default_avatar(self) -> Asset:
        """The default avatar Fluxer shows for this user."""
        return Asset._from_default_avatar(self._http, self.id)

    @property
    def display_avatar(self) -> Asset:
        """The avatar shown for this user: `avatar`, or `default_avatar`."""
        return self.avatar or self.default_avatar

    @property
    def banner(self) -> Asset | None:
        """The user's profile banner, or `None` when they have none."""
        if self.banner_hash:
            return Asset._from_banner(self._http, self.id, self.banner_hash)
        return None

    @property
    def avatar_url(self) -> str | None:
        """The URL of `avatar`, or `None` when the user has the default avatar."""
        avatar = self.avatar
        return avatar.url if avatar else None

    @property
    def default_avatar_url(self) -> str:
        """The URL of `default_avatar`."""
        return self.default_avatar.url

    @property
    def display_avatar_url(self) -> str:
        """The URL of `display_avatar`."""
        return self.display_avatar.url

    @property
    def banner_url(self) -> str | None:
        """The URL of `banner`, or `None` when the user has no banner."""
        banner = self.banner
        return banner.url if banner else None

    async def create_dm(self) -> Channel:
        """Open a DM channel with this user.

        Returns the existing DM channel if one is already open.

        Returns:
            The DM channel.

        Raises:
            RuntimeError: The user is not bound to an HTTP client.
            Forbidden: You can't open a DM with this user.
            HTTPException: Opening the DM failed.
        """
        # Circular import: models.channel imports this module at top level.
        from .channel import Channel  # noqa: PLC0415

        if self._http is None:
            raise RuntimeError("User is not bound to an HTTP client")
        data = await self._http.create_dm(self.id)
        return _snapshot(Channel.from_data, data, self._http)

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
        """Send a direct message to this user.

        Opens (or reuses) the DM channel with `create_dm()`, then sends the
        message there with `Channel.send()`.

        Args:
            content: The message text.
            embed: A single embed to include.
            embeds: A list of embeds to include.
            file: A single file to attach.
            files: A list of files to attach.
            **kwargs: Other keyword arguments accepted by `Channel.send()`, such
                as `reference` or `allowed_mentions`.

        Returns:
            The message that was sent.

        Raises:
            RuntimeError: The user is not bound to an HTTP client.
            Forbidden: You can't message this user, for example because they
                don't accept DMs from you.
            HTTPException: Opening the DM or sending the message failed.
        """
        channel = await self.create_dm()
        return await channel.send(
            content, embed=embed, embeds=embeds, file=file, files=files, **kwargs
        )

    def __eq__(self, other: object) -> bool:
        """Return whether `other` is a user or member with the same ID."""
        if isinstance(other, User):
            return self.id == other.id
        # Defer to the other operand so a GuildMember compares equal by ID.
        return NotImplemented

    def __hash__(self) -> int:
        """Return a hash of the user ID."""
        return hash(self.id)

    def __str__(self) -> str:
        """Return `display_name`."""
        return self.global_name or self.username


__all__ = ("PendingBulkMessageDeletion", "User")
