"""Enumerations of Fluxer protocol values.

Covers gateway opcodes and close codes, channel, message and webhook types,
presence statuses and permission bits.
"""

from __future__ import annotations

import enum

# =============================================================================
# Gateway Opcodes
# Values come from the Fluxer Gateway Protocol Reference.
# =============================================================================


class GatewayOpcode(enum.IntEnum):
    """Gateway opcodes: the ``op`` field that says what a gateway payload is.

    The client sends and handles these for you; you only need them when working
    with raw gateway payloads.

    Attributes:
        DISPATCH: Server to client. An event, named in ``t``.
        HEARTBEAT: Both ways. Keeps the connection alive.
        IDENTIFY: Client to server. Starts a new session.
        PRESENCE_UPDATE: Client to server. Sets the session's status and custom
            status.
        VOICE_STATE_UPDATE: Client to server. Joins, moves between or leaves voice
            channels.
        RESERVED_5: Reserved (Voice Server Ping). The gateway closes a client
            that sends it.
        VOICE_SERVER_PING: Deprecated alias of `RESERVED_5`. Never send it.
        RESUME: Client to server. Restores a dropped session.
        RECONNECT: Server to client. The client should reconnect and resume.
        REQUEST_GUILD_MEMBERS: Client to server. Asks for a guild's members.
        INVALID_SESSION: Server to client. The session is invalid; identify again.
        HELLO: Server to client. Sent on connect, with the heartbeat interval.
        HEARTBEAT_ACK: Server to client. Acknowledges a heartbeat.
        RESERVED_12: Server to client. Gateway Error: a refused voice join.
        GATEWAY_ERROR: Alias of `RESERVED_12`.
        LAZY_REQUEST: Client to server. Subscribes to guild member list and
            channel updates.
        REQUEST_GUILD_COUNTS: Client to server. Asks for guild member and
            presence counts.
        REQUEST_CHANNEL_MEMBER_COUNTS: Client to server. Asks for channel member
            counts.
    """

    DISPATCH = 0  # Server -> Client: An event was dispatched
    HEARTBEAT = 1  # Bidirectional: Maintain connection / request heartbeat
    IDENTIFY = 2  # Client -> Server: Start a new session
    PRESENCE_UPDATE = 3  # Client -> Server: Update client presence/status
    VOICE_STATE_UPDATE = 4  # Client -> Server: Join/move/leave voice channels
    RESERVED_5 = 5
    VOICE_SERVER_PING = RESERVED_5  # Deprecated compatibility alias; never send.
    RESUME = 6  # Client -> Server: Resume a dropped connection
    RECONNECT = 7  # Server -> Client: Client should reconnect
    REQUEST_GUILD_MEMBERS = 8  # Client -> Server: Request guild member list
    INVALID_SESSION = 9  # Server -> Client: Session is invalid
    HELLO = 10  # Server -> Client: Sent on connect, contains heartbeat_interval
    HEARTBEAT_ACK = 11  # Server -> Client: Acknowledgement of heartbeat
    RESERVED_12 = 12
    GATEWAY_ERROR = (
        RESERVED_12  # Deprecated compatibility alias; not a protocol error frame.
    )
    LAZY_REQUEST = 14  # Client -> Server: Guild subscription/lazy load state
    REQUEST_GUILD_COUNTS = 15  # Client -> Server: Request guild statistics
    REQUEST_CHANNEL_MEMBER_COUNTS = 16  # Client -> Server: Request channel metrics


# =============================================================================
# Gateway Intents
# Deprecated compatibility masks; Fluxer has no intents field.
# =============================================================================


class Intents(enum.IntFlag):
    """Deprecated gateway intent flags, kept so existing code still imports.

    Fluxer has no intents: identify has no intents field and these values don't
    change which events you receive. Passing `intents=` to `Client` emits a
    `DeprecationWarning`. To limit the events a session receives, use Fluxer's
    event filtering instead.

    The members keep the equivalent names and bit values (`GUILDS`, `GUILD_MEMBERS`,
    `GUILD_MESSAGES`, `MESSAGE_CONTENT` and so on), and combine with ``|``.
    """

    GUILDS = 1 << 0
    GUILD_MEMBERS = 1 << 1
    GUILD_MODERATION = 1 << 2
    GUILD_EMOJIS_AND_STICKERS = 1 << 3
    GUILD_INTEGRATIONS = 1 << 4
    GUILD_WEBHOOKS = 1 << 5
    GUILD_INVITES = 1 << 6
    GUILD_VOICE_STATES = 1 << 7
    GUILD_PRESENCES = 1 << 8
    GUILD_MESSAGES = 1 << 9
    GUILD_MESSAGE_REACTIONS = 1 << 10
    GUILD_MESSAGE_TYPING = 1 << 11
    DIRECT_MESSAGES = 1 << 12
    DIRECT_MESSAGE_REACTIONS = 1 << 13
    DIRECT_MESSAGE_TYPING = 1 << 14
    MESSAGE_CONTENT = 1 << 15

    @classmethod
    def default(cls) -> Intents:
        """Return the flags the equivalent enables by default.

        That is every flag except `GUILD_MEMBERS`, `GUILD_PRESENCES` and
        `MESSAGE_CONTENT`.

        Returns:
            The combined flags. They have no effect on Fluxer.
        """
        value = cls(0)
        for intent in cls:
            if intent not in (
                cls.GUILD_MEMBERS,
                cls.GUILD_PRESENCES,
                cls.MESSAGE_CONTENT,
            ):
                value |= intent
        return value

    @classmethod
    def all(cls) -> Intents:
        """Return every flag combined.

        Returns:
            The combined flags. They have no effect on Fluxer.
        """
        value = cls(0)
        for intent in cls:
            value |= intent
        return value

    @classmethod
    def none(cls) -> Intents:
        """Return an empty set of flags.

        Returns:
            A value of ``0``.
        """
        return cls(0)


# =============================================================================
# Gateway Close Codes
# =============================================================================


class GatewayCloseCode(enum.IntEnum):
    """WebSocket close codes the Fluxer gateway sends when it closes a connection.

    The client reconnects on its own unless `is_reconnectable` is `False`.

    Attributes:
        UNKNOWN_ERROR: Something went wrong on the gateway; reconnect.
        UNKNOWN_OPCODE: The client sent an unknown or server-only opcode.
        DECODE_ERROR: The client sent a payload that couldn't be decoded.
        NOT_AUTHENTICATED: The client sent a command before identifying.
        AUTHENTICATION_FAILED: The token is invalid. Not reconnectable.
        ALREADY_AUTHENTICATED: The client identified or resumed twice.
        INVALID_SEQ: The sequence sent in a heartbeat or resume was invalid.
        RATE_LIMITED: The client sent payloads too quickly.
        SESSION_TIMED_OUT: No heartbeat was received in time.
        INVALID_SHARD: The identify ``shard`` pair was invalid. Not reconnectable.
        SHARDING_REQUIRED: The bot is in too many guilds for one session and must
            shard. Not reconnectable.
        INVALID_API_VERSION: The gateway API version is missing or unsupported.
            Not reconnectable.
        ACK_BACKPRESSURE: Legacy name for code 4013, which the Fluxer docs don't
            list.
    """

    UNKNOWN_ERROR = 4000
    UNKNOWN_OPCODE = 4001
    DECODE_ERROR = 4002
    NOT_AUTHENTICATED = 4003
    AUTHENTICATION_FAILED = 4004
    ALREADY_AUTHENTICATED = 4005
    INVALID_SEQ = 4007
    RATE_LIMITED = 4008
    SESSION_TIMED_OUT = 4009
    INVALID_SHARD = 4010
    SHARDING_REQUIRED = 4011
    INVALID_API_VERSION = 4012
    ACK_BACKPRESSURE = 4013  # Legacy name; this is not a documented Fluxer close code.

    @property
    def is_reconnectable(self) -> bool:
        """Whether the client should reconnect after this close code.

        `False` for `AUTHENTICATION_FAILED`, `INVALID_SHARD`, `SHARDING_REQUIRED`
        and `INVALID_API_VERSION`, which reconnecting can't fix.
        """
        non_reconnectable = {
            self.AUTHENTICATION_FAILED,
            self.INVALID_SHARD,
            self.SHARDING_REQUIRED,
            self.INVALID_API_VERSION,
        }
        return self not in non_reconnectable


# =============================================================================
# Channel Types
# =============================================================================


class ChannelType(enum.IntEnum):
    """The type of a channel, as found in `Channel.type`.

    Attributes:
        GUILD_TEXT: A guild text channel.
        DM: A direct message between two users.
        GUILD_VOICE: A guild voice channel, which also has messages.
        GROUP_DM: A group direct message.
        GUILD_CATEGORY: A guild category that holds other channels.
        GUILD_ANNOUNCEMENT: A text channel whose messages can be published to the
            channels that follow it.
        ANNOUNCEMENT_THREAD: A thread in an announcement channel.
        PUBLIC_THREAD: A thread anyone who can view the parent channel can see.
        PRIVATE_THREAD: A thread only its members and thread moderators can see.
        GUILD_FORUM: A channel of posts (threads), with no messages of its own.
        GUILD_MEDIA: A forum channel that can hide media download options.
        GUILD_LINK: A guild channel that links to a URL and has no messages.
        NOTES: The current user's personal notes channel, whose ID is the user's
            ID.
    """

    GUILD_TEXT = 0
    DM = 1
    GUILD_VOICE = 2
    GROUP_DM = 3
    GUILD_CATEGORY = 4
    GUILD_ANNOUNCEMENT = 5
    ANNOUNCEMENT_THREAD = 10
    PUBLIC_THREAD = 11
    PRIVATE_THREAD = 12
    GUILD_FORUM = 15
    GUILD_MEDIA = 16
    GUILD_LINK = 998
    NOTES = 999


THREAD_CHANNEL_TYPES = frozenset(
    {
        ChannelType.ANNOUNCEMENT_THREAD,
        ChannelType.PUBLIC_THREAD,
        ChannelType.PRIVATE_THREAD,
    }
)


class MessageReferenceType(enum.IntEnum):
    """The kind of a message reference; works like the equivalent.

    Attributes:
        default: A reply, a published copy's source or a thread start.
        reply: Alias of ``default``.
        forward: A forward; the content arrives in ``message_snapshots``.
    """

    default = 0
    reply = 0
    forward = 1


class MessageType(enum.IntEnum):
    """The type of a message, as found in `Message.type`, with the equivalent names.

    Fluxer can only edit, pin or reply to ``default`` and ``reply`` messages.

    Attributes:
        default: An ordinary message.
        recipient_add: Someone was added to a group DM or thread.
        recipient_remove: Someone was removed from a group DM or thread.
        call: A call in a private channel.
        channel_name_change: A group DM or thread was renamed.
        channel_icon_change: A group DM icon was changed.
        pins_add: A message was pinned.
        new_member: A member joined.
        channel_follow_add: The channel started following an announcement channel.
        thread_created: A thread was created from the channel.
        reply: A reply to another message.
        thread_starter_message: The first message of a thread started from a
            message.
    """

    default = 0
    recipient_add = 1
    recipient_remove = 2
    call = 3
    channel_name_change = 4
    channel_icon_change = 5
    pins_add = 6
    new_member = 7
    channel_follow_add = 12
    thread_created = 18
    reply = 19
    thread_starter_message = 21


class WebhookType(enum.IntEnum):
    """The kind of a webhook, as found in `Webhook.type`.

    Attributes:
        incoming: Posts the messages its token holder sends.
        channel_follower: Posts copies of messages published in a followed
            announcement channel; it has no token.
    """

    incoming = 1
    channel_follower = 2


class ForumOrderType(enum.IntEnum):
    """Default sort order of posts in a forum or media channel.

    Attributes:
        latest_activity: Sort posts by latest activity.
        creation_date: Sort posts by creation time.
    """

    latest_activity = 0
    creation_date = 1


class ForumLayoutType(enum.IntEnum):
    """Default layout of posts in a forum channel; media channels ignore it.

    Attributes:
        not_set: No layout is set.
        list_view: Show posts as a list.
        gallery_view: Show posts as a grid of tiles.
    """

    not_set = 0
    list_view = 1
    gallery_view = 2


class Status(str, enum.Enum):
    """A user's presence status, as published to other users.

    A user who selected ``invisible`` is published as ``offline``, so
    ``invisible`` is only ever seen on the current user's own settings.

    Attributes:
        online: The user is online.
        idle: The user is idle.
        dnd: The user selected Do Not Disturb.
        do_not_disturb: Alias of ``dnd``.
        invisible: The user selected invisible.
        offline: The user is offline or invisible.
    """

    online = "online"
    idle = "idle"
    dnd = "dnd"
    do_not_disturb = "dnd"
    invisible = "invisible"
    offline = "offline"

    def __str__(self) -> str:
        """Return the status string, such as ``"online"``, like the equivalent."""
        return self.value


# =============================================================================
# Permissions
# =============================================================================


class Permissions(enum.IntFlag):
    """Permission bits, as stored on roles and channel overwrites.

    Each member is one bit of a permission integer. Combine them with ``|`` and
    test them with ``&``:

    ```python
    perms = Permissions.SEND_MESSAGES | Permissions.READ_MESSAGE_HISTORY
    can_ban = bool(role.permissions & Permissions.BAN_MEMBERS)
    ```

    Note:
        `MANAGE_THREADS`, `CREATE_PUBLIC_THREADS`, `CREATE_PRIVATE_THREADS`,
        `SEND_MESSAGES_IN_THREADS` and `VIEW_CHANNEL_MEMBERS` are feature-gated
        on Fluxer: the API only accepts them in a request that declares the
        feature they belong to.

    Attributes:
        CREATE_INSTANT_INVITE: Create invites to guild channels.
        CREATE_INVITE: Alias of `CREATE_INSTANT_INVITE`.
        KICK_MEMBERS: Remove members from the guild.
        BAN_MEMBERS: Ban and unban members.
        ADMINISTRATOR: Grants every permission and ignores channel overwrites.
        MANAGE_CHANNELS: Create, edit, reorder and delete guild channels.
        MANAGE_GUILD: Edit guild settings, invites, the vanity URL and discovery.
        ADD_REACTIONS: Add new reactions to messages.
        VIEW_AUDIT_LOG: Read the guild audit log.
        PRIORITY_SPEAKER: Use priority speaker in voice channels (enforced by the
            client app).
        STREAM: Share your screen or camera in voice channels.
        VIEW_CHANNEL: See a channel.
        SEND_MESSAGES: Send messages, create forum posts and publish your own
            announcements.
        SEND_TTS_MESSAGES: Send text-to-speech messages.
        MANAGE_MESSAGES: Delete other members' messages and reactions, bulk
            delete messages, and edit other members' message flags and
            attachments.
        EMBED_LINKS: Have links in your messages expanded into embeds.
        ATTACH_FILES: Attach files to messages.
        READ_MESSAGE_HISTORY: Read messages older than the guild's message
            history cutoff (or any past message when there is no cutoff).
        MENTION_EVERYONE: Use the ``@everyone`` and ``@here`` mentions.
        USE_EXTERNAL_EMOJIS: Use emojis from other guilds.
        USE_EXTERNAL_STICKERS: Use stickers from other guilds.
        MODERATE_MEMBERS: Time out members.
        CREATE_EXPRESSIONS: Create emojis and stickers, and edit or delete your
            own.
        PIN_MESSAGES: Pin and unpin messages.
        BYPASS_SLOWMODE: Ignore the channel's slowmode.
        UPDATE_RTC_REGION: Change the voice region of a voice channel.
        VIEW_CHANNEL_MEMBERS: See a channel's member list. Feature-gated.
        MANAGE_THREADS: Archive, lock, rename and delete threads, and see every
            private thread. Feature-gated.
        CREATE_PUBLIC_THREADS: Start public and announcement threads.
            Feature-gated.
        CREATE_PRIVATE_THREADS: Start private threads. Feature-gated.
        SEND_MESSAGES_IN_THREADS: Send messages in threads and add members to
            them. Feature-gated.
        CONNECT: Connect to voice channels.
        SPEAK: Talk in voice channels.
        MUTE_MEMBERS: Mute other members in voice channels.
        DEAFEN_MEMBERS: Deafen other members in voice channels.
        MOVE_MEMBERS: Move members between voice channels or disconnect them.
        USE_VAD: Use voice activity detection instead of push-to-talk (enforced
            by the client app).
        USE_VOICE_ACTIVITY_DETECTION: Alias of `USE_VAD`.
        CHANGE_NICKNAME: Change your own nickname.
        MANAGE_NICKNAMES: Change other members' nicknames.
        MANAGE_ROLES: Manage and assign roles below your highest role, and edit
            channel permission overwrites.
        MANAGE_WEBHOOKS: Create, edit and delete webhooks, and follow
            announcement channels.
        MANAGE_EXPRESSIONS: Edit and delete emojis and stickers other members
            created.
    """

    # -- General --
    CREATE_INSTANT_INVITE = 1 << 0
    CREATE_INVITE = CREATE_INSTANT_INVITE
    KICK_MEMBERS = 1 << 1
    BAN_MEMBERS = 1 << 2
    ADMINISTRATOR = 1 << 3
    MANAGE_CHANNELS = 1 << 4
    MANAGE_GUILD = 1 << 5
    ADD_REACTIONS = 1 << 6
    VIEW_AUDIT_LOG = 1 << 7
    PRIORITY_SPEAKER = 1 << 8
    STREAM = 1 << 9
    VIEW_CHANNEL = 1 << 10
    SEND_MESSAGES = 1 << 11
    SEND_TTS_MESSAGES = 1 << 12
    MANAGE_MESSAGES = 1 << 13
    EMBED_LINKS = 1 << 14
    ATTACH_FILES = 1 << 15
    READ_MESSAGE_HISTORY = 1 << 16
    MENTION_EVERYONE = 1 << 17
    USE_EXTERNAL_EMOJIS = 1 << 18
    USE_EXTERNAL_STICKERS = 1 << 37
    MODERATE_MEMBERS = 1 << 40
    CREATE_EXPRESSIONS = 1 << 43
    PIN_MESSAGES = 1 << 51
    BYPASS_SLOWMODE = 1 << 52
    UPDATE_RTC_REGION = 1 << 53
    VIEW_CHANNEL_MEMBERS = 1 << 54

    # -- Threads --
    MANAGE_THREADS = 1 << 34
    CREATE_PUBLIC_THREADS = 1 << 35
    CREATE_PRIVATE_THREADS = 1 << 36
    SEND_MESSAGES_IN_THREADS = 1 << 38

    # -- Voice --
    CONNECT = 1 << 20
    SPEAK = 1 << 21
    MUTE_MEMBERS = 1 << 22
    DEAFEN_MEMBERS = 1 << 23
    MOVE_MEMBERS = 1 << 24
    USE_VAD = 1 << 25
    USE_VOICE_ACTIVITY_DETECTION = USE_VAD

    # -- Member management --
    CHANGE_NICKNAME = 1 << 26
    MANAGE_NICKNAMES = 1 << 27
    MANAGE_ROLES = 1 << 28
    MANAGE_WEBHOOKS = 1 << 29
    MANAGE_EXPRESSIONS = 1 << 30


__all__ = (
    "GatewayOpcode",
    "Intents",
    "GatewayCloseCode",
    "ChannelType",
    "MessageReferenceType",
    "MessageType",
    "WebhookType",
    "ForumOrderType",
    "ForumLayoutType",
    "Permissions",
    "Status",
)
