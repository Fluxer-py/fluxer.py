"""fluxer.py: an async Python wrapper for the Fluxer API.

The top-level package re-exports the client, the command framework's `Bot`, the
models, enums, flags and errors, so most code only needs `import fluxer`.
"""

__version__ = "0.5.0-alpha.7.dev0"
__title__ = "fluxer.py"
__author__ = "Emil"
__license__ = "MIT"

# Core classes
from .client import Client
from .shard import AutoShardedClient, ShardInfo
from .ext.commands import Bot, when_mentioned_or, when_mentioned
from .cog import Cog
from .enums import (
    ChannelType,
    GatewayCloseCode,
    GatewayOpcode,
    ForumLayoutType,
    ForumOrderType,
    Intents,
    MessageReferenceType,
    MessageType,
    Permissions,
    Status,
    WebhookType,
)
from .audit_logs import AuditLogEntry
from .invite import Invite
from .raw_models import (
    RawBulkMessageDeleteEvent,
    RawMemberRemoveEvent,
    RawMessageDeleteEvent,
    RawMessageUpdateEvent,
    RawPresenceUpdateEvent,
    RawThreadDeleteEvent,
    RawThreadMembersUpdate,
    RawThreadUpdateEvent,
    RawTypingEvent,
)
from .asset import Asset
from .file import File
from .flags import AttachmentFlags, ChannelFlags, MessageFlags
from .fluxer_models import (
    SearchAuthorType,
    SearchContentType,
    SearchEmbedType,
    SearchIndexing,
    SearchResponse,
    SearchResult,
    SearchScope,
    SearchSortBy,
    SearchSortOrder,
)
from .sticker import Sticker
from .http import HTTPClient

# Checks
from .activity import Activity, BaseActivity, CustomActivity, Game, Spotify, Streaming
from .checks import has_role, has_permission
from .colour import Color, Colour
from .mentions import AllowedMentions
from .object import Object
from .permissions import (
    ChannelPermissionOverwrite,
    PermissionOverwrite,
    PermissionOverwritePayload,
    PermissionOverwriteType,
)

# Errors
from .errors import (
    BadRequest,
    FluxerException,
    Forbidden,
    GatewayException,
    GatewayNotConnected,
    HTTPException,
    LoginFailure,
    NotFound,
    RateLimited,
    Unauthorized,
)

# Models
from .models import (
    Channel,
    ChannelMention,
    CustomStatus,
    Embed,
    EmbedAuthor,
    EmbedField,
    EmbedFooter,
    EmbedMedia,
    EmbedProvider,
    MessageCall,
    Emoji,
    Guild,
    GuildMember,
    Message,
    MessageReference,
    MessageSnapshot,
    DeletedReferencedMessage,
    CrosspostSourceGuild,
    PartialMessage,
    RawReactionActionEvent,
    RawReactionClearEmojiEvent,
    RawReactionClearEvent,
    Reaction,
    Role,
    ThreadMember,
    ThreadMetadata,
    ForumTag,
    ForumPostData,
    ThreadSearchResult,
    ThreadWithMessage,
    User,
    UserProfile,
    VoiceState,
    Webhook,
    WebhookMessage,
)

# Voice support is optional so only import if available
try:
    from .voice import FFmpegPCMAudio as FFmpegPCMAudio, VoiceClient as VoiceClient
except ImportError:
    pass

# Utilities
from .utils import datetime_to_snowflake, snowflake_to_datetime

__all__ = [
    # Checks
    "Activity",
    "BaseActivity",
    "CustomActivity",
    "Game",
    "Spotify",
    "Streaming",
    "has_role",
    "has_permission",
    "AllowedMentions",
    "Color",
    "Colour",
    "Object",
    # Client
    "Bot",
    "Client",
    "AutoShardedClient",
    "ShardInfo",
    "when_mentioned",
    "when_mentioned_or",
    "Cog",
    "Asset",
    "File",
    "HTTPClient",
    # Enums
    "ChannelType",
    "MessageReferenceType",
    "MessageType",
    "WebhookType",
    "ForumLayoutType",
    "ForumOrderType",
    "GatewayCloseCode",
    "GatewayOpcode",
    "Intents",
    "Permissions",
    "Status",
    "AttachmentFlags",
    "MessageFlags",
    "ChannelFlags",
    "PermissionOverwriteType",
    "SearchAuthorType",
    "SearchContentType",
    "SearchEmbedType",
    "SearchScope",
    "SearchSortBy",
    "SearchSortOrder",
    # Errors
    "BadRequest",
    "FluxerException",
    "Forbidden",
    "GatewayException",
    "GatewayNotConnected",
    "HTTPException",
    "LoginFailure",
    "NotFound",
    "RateLimited",
    "Unauthorized",
    # Models
    "AuditLogEntry",
    "Channel",
    "ChannelPermissionOverwrite",
    "ChannelMention",
    "CustomStatus",
    "Embed",
    "EmbedAuthor",
    "EmbedField",
    "EmbedFooter",
    "EmbedMedia",
    "EmbedProvider",
    "MessageCall",
    "Emoji",
    "Guild",
    "GuildMember",
    "Invite",
    "Message",
    "MessageReference",
    "MessageSnapshot",
    "DeletedReferencedMessage",
    "CrosspostSourceGuild",
    "PartialMessage",
    "PermissionOverwrite",
    "PermissionOverwritePayload",
    "RawBulkMessageDeleteEvent",
    "RawMemberRemoveEvent",
    "RawMessageDeleteEvent",
    "RawMessageUpdateEvent",
    "RawPresenceUpdateEvent",
    "RawReactionActionEvent",
    "RawReactionClearEmojiEvent",
    "RawReactionClearEvent",
    "RawThreadDeleteEvent",
    "RawThreadMembersUpdate",
    "RawThreadUpdateEvent",
    "RawTypingEvent",
    "Reaction",
    "Role",
    "SearchIndexing",
    "SearchResponse",
    "SearchResult",
    "ThreadMember",
    "ThreadMetadata",
    "ForumTag",
    "ForumPostData",
    "ThreadSearchResult",
    "ThreadWithMessage",
    "User",
    "UserProfile",
    "VoiceState",
    "Webhook",
    "WebhookMessage",
    # Utils
    "datetime_to_snowflake",
    "snowflake_to_datetime",
    "Sticker",
    # Voice (present only when the 'voice' extra is installed)
]

# Optional names are exported only when the integration imported successfully.
if "VoiceClient" in globals():
    __all__.extend(["FFmpegPCMAudio", "VoiceClient"])
