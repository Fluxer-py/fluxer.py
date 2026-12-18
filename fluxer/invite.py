"""Fluxer invites and the partial guild and channel objects embedded in them."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from ._endpoints import asset_url
from .asset import _GuildImages
from .models.user import User

if TYPE_CHECKING:
    from .http import HTTPClient


@dataclass(slots=True)
class PartialGuild(_GuildImages):
    """The public summary of a guild, as embedded in an invite.

    You get this from `Invite.guild`. It also has the `icon`, `banner`,
    `splash` and `embed_splash` assets and their `*_url` properties.

    Attributes:
        id: The ID of the guild.
        name: The name of the guild, or an empty string when the payload omits
            it.
        icon_hash: The hash of the guild icon, or `None`.
        banner_hash: The hash of the guild banner, or `None`.
        banner_width: The banner width in pixels, or `None`.
        banner_height: The banner height in pixels, or `None`.
        splash_hash: The hash of the invite splash image, or `None`.
        splash_width: The splash width in pixels, or `None`.
        splash_height: The splash height in pixels, or `None`.
        splash_card_alignment: Where the invite card sits on the splash, as
            a raw splash card alignment integer.
        embed_splash_hash: The hash of the splash shown in invite embeds, or
            `None`.
        embed_splash_width: The embed splash width in pixels, or `None`.
        embed_splash_height: The embed splash height in pixels, or `None`.
        features: The guild's enabled feature strings.
    """

    id: int
    name: str = ""
    icon_hash: str | None = None
    banner_hash: str | None = None
    banner_width: int | None = None
    banner_height: int | None = None
    splash_hash: str | None = None
    splash_width: int | None = None
    splash_height: int | None = None
    splash_card_alignment: int = 0
    embed_splash_hash: str | None = None
    embed_splash_width: int | None = None
    embed_splash_height: int | None = None
    features: list[str] = field(default_factory=list)
    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> PartialGuild:
        """Build a partial guild from a Fluxer partial guild object.

        Args:
            data: The partial guild object.
            http: HTTP client used to build asset URLs.

        Returns:
            The parsed guild summary.
        """
        return cls(
            id=int(data["id"]),
            name=data.get("name") or "",
            icon_hash=data.get("icon"),
            banner_hash=data.get("banner"),
            banner_width=data.get("banner_width"),
            banner_height=data.get("banner_height"),
            splash_hash=data.get("splash"),
            splash_width=data.get("splash_width"),
            splash_height=data.get("splash_height"),
            splash_card_alignment=data.get("splash_card_alignment", 0),
            embed_splash_hash=data.get("embed_splash"),
            embed_splash_width=data.get("embed_splash_width"),
            embed_splash_height=data.get("embed_splash_height"),
            features=list(data.get("features", [])),
            _http=http,
        )


@dataclass(slots=True)
class PartialInviteRecipient:
    """A group DM recipient listed on a group DM invite.

    You get these from `PartialInviteChannel.recipients`.

    Attributes:
        username: The recipient's username.
    """

    username: str

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> PartialInviteRecipient:
        """Build a recipient from a Fluxer partial invite recipient object.

        Args:
            data: The partial invite recipient object.

        Returns:
            The parsed recipient.
        """
        return cls(username=data.get("username", ""))


@dataclass(slots=True)
class PartialInviteChannel:
    """The channel an invite targets.

    You get this from `Invite.channel`.

    Attributes:
        id: The ID of the channel.
        name: The name of the channel, or `None` (a group DM may have none).
        type: The channel type as a raw integer.
        recipients: The members of the group DM, on a group DM invite. Empty
            for a guild invite.
    """

    id: int
    name: str | None = None
    type: int = 0
    recipients: list[PartialInviteRecipient] = field(default_factory=list)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> PartialInviteChannel:
        """Build a channel summary from a Fluxer partial invite channel object.

        Args:
            data: The partial invite channel object.

        Returns:
            The parsed channel summary.
        """
        return cls(
            id=int(data["id"]),
            name=data.get("name"),
            type=data.get("type", 0),
            recipients=[
                PartialInviteRecipient.from_data(item)
                for item in data.get("recipients", [])
            ],
        )


@dataclass(slots=True)
class Invite:
    """A Fluxer invite to a guild or a group DM.

    You get these from the invite fetch, create and list methods and the invite
    events. `str(invite)` gives its URL. The creation and usage fields (`created_at`,
    `uses`, `max_uses`, `max_age`) are only set on invites from create and list
    routes, which return invite metadata.

    Attributes:
        code: The invite code.
        guild_id: The ID of the guild the invite joins, or `None` for a group
            DM invite.
        channel_id: The ID of the channel the invite targets, or `None` when
            the payload has none.
        inviter_id: The ID of the user who created the invite, or `None` (a
            custom invite URL has no inviter).
        raw_data: The invite payload, for fields fluxer.py doesn't model.
            Hidden from `repr()`.
        type: The invite type: `0` for a guild, `1` for a group DM. `None`
            when the payload omits it.
        member_count: The guild's member count, or the group DM's recipient
            count. `None` when the payload omits it.
        presence_count: The guild's online member count, or `None`.
        expires_at: When the invite stops working, as an ISO 8601 string, or
            `None` when it never expires.
        temporary: Whether joining through the invite gives temporary
            membership, or `None` when the payload omits it.
        created_at: When the invite was created, as an ISO 8601 string, or
            `None`.
        uses: How many users joined through the invite, or `None`.
        max_uses: The maximum number of joins (`0` is unlimited), or `None`.
        max_age: The invite's lifetime in seconds (`0` never expires), or
            `None`. Only set on guild invites.
        guild: The guild the invite joins, or `None` for a group DM invite or
            when the payload only has its ID.
        channel: The channel the invite targets, or `None` when the payload
            only has its ID.
        inviter: The user who created the invite, or `None`.
    """

    code: str
    guild_id: int | None = None
    channel_id: int | None = None
    inviter_id: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)
    type: int | None = None
    member_count: int | None = None
    presence_count: int | None = None
    expires_at: str | None = None
    temporary: bool | None = None
    created_at: str | None = None
    uses: int | None = None
    max_uses: int | None = None
    max_age: int | None = None
    guild: PartialGuild | None = None
    channel: PartialInviteChannel | None = None
    inviter: User | None = None

    _http: HTTPClient | None = field(default=None, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> "Invite":
        """Build an invite from a Fluxer invite or invite metadata object.

        Also accepts invite event payloads, which carry `guild_id`, `channel_id`
        and `inviter_id` instead of nested objects.

        Args:
            data: The invite object or event payload.
            http: HTTP client used by `url` and `delete()`.

        Returns:
            The parsed invite.
        """
        guild = data.get("guild") or data.get("guild_id")
        channel = data.get("channel") or data.get("channel_id")
        inviter = data.get("inviter") or data.get("inviter_id")
        return cls(
            code=data.get("code") or data.get("invite_code") or "",
            guild_id=int(guild["id"] if isinstance(guild, dict) else guild)
            if guild
            else None,
            channel_id=int(channel["id"] if isinstance(channel, dict) else channel)
            if channel
            else None,
            inviter_id=int(inviter["id"] if isinstance(inviter, dict) else inviter)
            if inviter
            else None,
            raw_data=dict(data),
            type=data.get("type"),
            member_count=data.get("member_count"),
            presence_count=data.get("presence_count"),
            expires_at=data.get("expires_at"),
            temporary=data.get("temporary"),
            created_at=data.get("created_at"),
            uses=data.get("uses"),
            max_uses=data.get("max_uses"),
            max_age=data.get("max_age"),
            guild=PartialGuild.from_data(guild, http)
            if isinstance(guild, dict)
            else None,
            channel=PartialInviteChannel.from_data(channel)
            if isinstance(channel, dict)
            else None,
            inviter=User.from_data(inviter, http)
            if isinstance(inviter, dict)
            else None,
            _http=http,
        )

    @property
    def url(self) -> str:
        """The invite link, on the instance's invite host.

        Raises `RuntimeError` when the invite isn't bound to an initialised
        client.
        """
        return asset_url(self._http, "invite", quote(self.code, safe=""))

    async def delete(self) -> None:
        """Delete this invite.

        For a guild invite, its creator can delete it; anyone else needs Manage
        Guild. For a group DM invite, you need to own the group.

        Raises:
            RuntimeError: The invite isn't bound to an HTTP client.
            Forbidden: You don't have permission to delete the invite.
            NotFound: The invite doesn't exist, or it is the guild's custom
                invite URL.
            HTTPException: Deleting the invite failed.
        """
        if self._http is None:
            raise RuntimeError("Invite is not bound to an HTTP client")
        await self._http.delete_invite(self.code)

    def __str__(self) -> str:
        """Return the invite URL.

        Returns:
            The same value as `url`.
        """
        return self.url


__all__ = ("Invite", "PartialGuild", "PartialInviteChannel", "PartialInviteRecipient")
