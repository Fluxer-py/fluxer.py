"""The `VoiceState` model: a user's voice connection state in a guild or call."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .member import GuildMember

if TYPE_CHECKING:
    from ..http import HTTPClient


@dataclass(slots=True)
class VoiceState:
    """A user's voice state: which voice channel a connection is in and how.

    Fluxer lets one user hold several voice connections at once, each with its
    own state identified by `connection_id`. You get these from
    `Guild.voice_states` and the `on_voice_state_update` event.

    Attributes:
        user_id: The ID of the user, or `None` when the payload omits it.
        guild_id: The ID of the guild the voice channel belongs to, or `None`
            in a DM or group DM call.
        channel_id: The ID of the voice channel, or `None` when the user left.
        connection_id: The ID of this voice connection, or `None` when the
            payload omits it.
        session_id: The ID of the gateway session that owns the connection,
            or `None`.
        mute: Whether a moderator muted the user in the guild.
        deaf: Whether a moderator deafened the user in the guild.
        self_mute: Whether the user muted their own microphone.
        self_deaf: Whether the user deafened themselves.
        self_stream: Whether the connection is sharing its screen. Always
            `False` in a guild voice channel when the user lacks the Stream
            permission.
        self_video: Whether the user is sending camera video.
        suppress: Whether the user is suppressed, for example because they
            lack the Speak permission.
        request_to_speak_timestamp: Kept for compatibility. Fluxer's voice
            state has no such field, so this is normally `None`.
        member: The user's guild member, or `None` in a call or when the
            payload omits it. Hidden from `repr()`.
        is_mobile: Whether the user is connected from a mobile app.
        viewer_stream_keys: The keys of the streams this connection is
            watching.
        e2ee_capable: Whether the user's app supports end-to-end encrypted
            call media.
        version: The version of this voice state, which only goes up; used to
            drop out-of-order updates. `None` when the payload omits it.
    """

    user_id: int | None
    guild_id: int | None = None
    channel_id: int | None = None
    connection_id: str | None = None
    session_id: str | None = None
    mute: bool = False
    deaf: bool = False
    self_mute: bool = False
    self_deaf: bool = False
    self_stream: bool = False
    self_video: bool = False
    suppress: bool = False
    request_to_speak_timestamp: str | None = None
    member: GuildMember | None = field(default=None, repr=False)

    is_mobile: bool = False
    viewer_stream_keys: list[str] = field(default_factory=list)
    e2ee_capable: bool = False
    version: int | None = None

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> VoiceState:
        """Build a voice state from a Fluxer voice state object.

        Args:
            data: The voice state object.
            http: HTTP client bound to the nested guild member.

        Returns:
            The parsed voice state.
        """
        return cls(
            user_id=int(data["user_id"]) if data.get("user_id") is not None else None,
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
            channel_id=int(data["channel_id"]) if data.get("channel_id") else None,
            connection_id=data.get("connection_id"),
            session_id=data.get("session_id"),
            is_mobile=data.get("is_mobile", False),
            viewer_stream_keys=list(data.get("viewer_stream_keys", [])),
            e2ee_capable=data.get("e2ee_capable", False),
            version=data.get("version"),
            mute=data.get("mute", False),
            deaf=data.get("deaf", False),
            self_mute=data.get("self_mute", False),
            self_deaf=data.get("self_deaf", False),
            self_stream=data.get("self_stream", False),
            self_video=data.get("self_video", False),
            suppress=data.get("suppress", False),
            request_to_speak_timestamp=data.get("request_to_speak_timestamp"),
            member=(
                GuildMember.from_data(data["member"], http)
                if data.get("member")
                else None
            ),
        )


__all__ = ("VoiceState",)
