"""Fluxer webhooks and the messages they post.

`Webhook` manages a webhook and sends messages through it, and `WebhookMessage` is a
message a webhook posted, which you can edit or delete with the webhook's token.
"""

from __future__ import annotations

from .._model_factory import _snapshot

from .._types import UNSET, UnsetType
from ..enums import MessageType, WebhookType
from ..flags import MessageFlags

from dataclasses import dataclass, field
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse, unquote

from .user import User
from .message import (
    ChannelMention,
    Message,
    MessageCall,
    MessageReference,
    MessageSnapshot,
    DeletedReferencedMessage,
)
from .attachment import Attachment
from .embed import Embed
from .reaction import Reaction
from ..sticker import Sticker

if TYPE_CHECKING:
    from ..file import File
    from ..http import HTTPClient
    from .forum import ForumTag


def _snowflake(value: Any) -> int | None:
    """Return the ID of a snowflake object or an int-like value."""
    if value is None:
        return None
    return int(getattr(value, "id", value))


@dataclass(slots=True)
class WebhookMessage:
    """A message posted by a Fluxer webhook.

    You get these from `Webhook.send(wait=True)`, `Webhook.fetch_message()` and
    `Webhook.edit_message()`. Unlike a regular `Message`, it remembers the webhook
    token, so `edit()` and `delete()` go through the webhook and need no bot
    permissions.

    Attributes:
        id: The ID of the message.
        channel_id: The ID of the channel (or thread) the message is in.
        content: The text of the message, empty when it has only embeds or files.
        author: The user the message is shown as, carrying the webhook's name and
            avatar (or the per-message overrides).
        timestamp: When the message was sent, as the raw ISO 8601 string from the
            payload.
        edited_timestamp: When the message was last edited, as a raw ISO 8601
            string, or `None` when it was never edited.
        embeds: The message's embeds.
        attachments: The files attached to the message.
        mentions: The users the message mentions.
        pinned: Whether the message is pinned.
        type: The message type, or the raw integer for a type fluxer.py doesn't
            know.
        flags: The message flags.
        tts: Whether the message is text-to-speech. Fluxer never makes webhook
            messages text-to-speech, so this is normally `False`.
        mention_everyone: Whether the message mentions `@everyone` or `@here`.
        nonce: The nonce sent with the message, or `None`.
        call: The call information on a call message, or `None`.
        mention_roles: The IDs of the roles the message mentions.
        mention_channels: The channels the message content links to.
        nsfw_emojis: The IDs of the custom emojis in the message that Fluxer
            classifies as explicit.
        users: Users referenced in the message text, embeds or snapshots without
            being notified.
        stickers: The stickers sent with the message.
        message_snapshots: Copies of the forwarded message, for a forward.
        reactions: The reactions on the message.
        message_reference: The reply or forward reference, or `None`.
        referenced_message: The message this one replies to, a
            `DeletedReferencedMessage` when it was deleted, or `None`.
        webhook_id: The ID of the webhook that posted the message.
        webhook_token: The token of the webhook that posted the message, used by
            `edit()` and `delete()`. `None` when unknown. Hidden from `repr()`.
    """

    id: int
    channel_id: int
    content: str
    author: User
    timestamp: str
    edited_timestamp: str | None = None

    embeds: list[Embed] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    mentions: list[User] = field(default_factory=list)
    pinned: bool = False

    type: MessageType | int = 0
    flags: MessageFlags = field(default_factory=MessageFlags)
    tts: bool = False
    mention_everyone: bool = False
    nonce: str | None = None
    call: MessageCall | None = None
    mention_roles: list[int] = field(default_factory=list)
    mention_channels: list[ChannelMention] = field(default_factory=list)
    nsfw_emojis: list[int] = field(default_factory=list)
    users: list[User] = field(default_factory=list)
    stickers: list[Sticker] = field(default_factory=list)
    message_snapshots: list[MessageSnapshot] = field(default_factory=list)
    reactions: list[Reaction] = field(default_factory=list)
    message_reference: MessageReference | None = None
    referenced_message: Message | DeletedReferencedMessage | None = None

    webhook_id: int | None = None
    webhook_token: str | None = field(default=None, repr=False)
    _http: HTTPClient | None = field(default=None, repr=False)
    _thread_id: int | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Normalize flags and bind the initial resolved message."""
        self.flags = MessageFlags(self.flags)
        if self.message_reference is not None:
            self.message_reference._bind_resolved(self.referenced_message)

    @property
    def reference(self) -> MessageReference | None:
        """The reply or forward reference, bound to its resolved message.

        `None` when the message isn't a reply or a forward.
        """
        if self.message_reference is not None:
            self.message_reference._bind_resolved(self.referenced_message)
        return self.message_reference

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        webhook_id: int | str | None = None,
        token: str | None = None,
    ) -> WebhookMessage:
        """Build a webhook message from a Fluxer message object.

        Args:
            data: The message object.
            http: HTTP client used by `edit()` and `delete()`.
            webhook_id: The webhook's ID; defaults to the payload's `webhook_id`.
            token: The webhook's token.

        Returns:
            The parsed message.
        """
        parsed = Message.from_data(data, http)
        return cls(
            id=int(data["id"]),
            channel_id=int(data["channel_id"]),
            content=data.get("content", ""),
            author=User.from_data(data["author"], http),
            timestamp=data["timestamp"],
            edited_timestamp=data.get("edited_timestamp"),
            embeds=parsed.embeds,
            attachments=parsed.attachments,
            mentions=[User.from_data(u, http) for u in data.get("mentions", [])],
            pinned=data.get("pinned", False),
            webhook_id=int(webhook_id) if webhook_id is not None else parsed.webhook_id,
            webhook_token=token,
            type=parsed.type,
            flags=parsed.flags,
            tts=parsed.tts,
            mention_everyone=parsed.mention_everyone,
            nonce=parsed.nonce,
            call=parsed.call,
            mention_roles=parsed.mention_roles,
            mention_channels=parsed.mention_channels,
            nsfw_emojis=parsed.nsfw_emojis,
            users=parsed.users,
            stickers=parsed.stickers,
            message_snapshots=parsed.message_snapshots,
            reactions=parsed.reactions,
            message_reference=parsed.message_reference,
            referenced_message=parsed.referenced_message,
            _http=http,
        )

    async def edit(
        self, content: str | None | UnsetType = UNSET, **kwargs: Any
    ) -> WebhookMessage:
        """Edit this message through its webhook.

        Only the fields you pass change.

        Args:
            content: The new text. `None` removes it; omit it to keep the
                current text.
            **kwargs: Other fields to change, as accepted by
                `Webhook.edit_message()`: `embeds` (a list of embed dicts; an
                empty list removes them), `allowed_mentions` and `flags`.

        Returns:
            The edited message.

        Raises:
            RuntimeError: The message isn't bound to an HTTP client, webhook ID
                and webhook token.
            Forbidden: The message wasn't posted by this webhook.
            NotFound: The message or webhook no longer exists.
            HTTPException: Editing the message failed, for example because
                nothing would be left in it or its thread is archived or locked.

        Note:
            Fluxer ignores `allowed_mentions` on webhook message edits and keeps
            the original mentions. Forwards can't be edited.
        """
        if self._http is None or self.webhook_id is None or self.webhook_token is None:
            raise RuntimeError("WebhookMessage is not bound to a webhook HTTP client")
        payload = {
            key: value
            for key, value in kwargs.items()
            if not isinstance(value, UnsetType)
        }
        if not isinstance(content, UnsetType):
            payload["content"] = content
        if self._thread_id is not None:
            payload["thread_id"] = self._thread_id
        data = await self._http.edit_webhook_message(
            self.webhook_id,
            self.webhook_token,
            self.id,
            **payload,
        )
        message = _snapshot(
            WebhookMessage.from_data,
            data,
            self._http,
            webhook_id=self.webhook_id,
            token=self.webhook_token,
        )
        message._thread_id = self._thread_id
        return message

    async def delete(self) -> None:
        """Delete this message through its webhook.

        Raises:
            RuntimeError: The message isn't bound to an HTTP client, webhook ID
                and webhook token.
            Forbidden: The message wasn't posted by this webhook.
            NotFound: The message or webhook no longer exists.
            HTTPException: Deleting the message failed.
        """
        if self._http is None or self.webhook_id is None or self.webhook_token is None:
            raise RuntimeError("WebhookMessage is not bound to a webhook HTTP client")
        thread = {"thread_id": self._thread_id} if self._thread_id is not None else {}
        await self._http.delete_webhook_message(
            self.webhook_id, self.webhook_token, self.id, **thread
        )


@dataclass(slots=True)
class PartialWebhookGuild:
    """The guild of the announcement channel a follower webhook follows.

    You get this from `Webhook.source_guild`.

    Attributes:
        id: The ID of the guild.
        name: The name of the guild.
        icon_hash: The guild's icon hash, or `None` when it has no icon.
    """

    id: int
    name: str
    icon_hash: str | None = None


@dataclass(slots=True)
class PartialWebhookChannel:
    """The announcement channel a follower webhook follows.

    You get this from `Webhook.source_channel`.

    Attributes:
        id: The ID of the announcement channel.
        name: The name of the announcement channel.
    """

    id: int
    name: str


def _webhook_type(value: Any) -> WebhookType | int:
    try:
        return WebhookType(value)
    except ValueError:
        return int(value)


@dataclass(slots=True)
class Webhook:
    """A Fluxer webhook, which posts messages into one guild channel.

    You get these from `Client.fetch_webhook()`, `Client.fetch_channel_webhooks()`,
    `Client.fetch_guild_webhooks()`, `Client.create_webhook()` and
    `Channel.follow()`, or build a token-only handle from a webhook URL with
    `Webhook.from_url()`.

    A handle with a token can send, fetch, edit and delete messages and execute the
    GitHub, Slack and Instatus callbacks. A token-only handle (from a URL, or from a
    payload without a `user`) also edits and deletes the webhook through its token,
    so it needs no bot permissions.

    Attributes:
        id: The ID of the webhook.
        guild_id: The ID of the guild the webhook is in, or `0` for a handle built
            from a URL.
        channel_id: The ID of the channel the webhook posts to, or `0` for a
            handle built from a URL.
        user: The user who created the webhook, or `None` when the payload
            doesn't include it (token routes and handles built from a URL).
        name: The default name the webhook posts under, 1 to 80 characters.
            A handle built from a URL uses the placeholder `"Webhook"`.
        avatar_hash: The hash of the avatar the webhook posts under, or `None`
            when it uses the default avatar.
        token: The secret token that executes the webhook. Empty for a channel
            follower webhook, which has no token. Hidden from `repr()`; anyone
            with the ID and token can post as, edit or delete the webhook.
        type: The webhook type: `WebhookType.incoming` or
            `WebhookType.channel_follower`, or the raw integer for an unknown
            type.
        source_guild: The guild of the followed announcement channel. Only set
            on a channel follower webhook while its creator can view that
            channel; `None` otherwise.
        source_channel: The followed announcement channel, under the same
            conditions as `source_guild`.
    """

    id: int
    guild_id: int
    channel_id: int
    user: User | None
    name: str
    avatar_hash: str | None
    token: str = field(repr=False)
    _token_only: bool = field(default=False, repr=False)
    _url_base: str | None = field(default=None, repr=False)

    _http: HTTPClient | None = field(default=None, repr=False)
    type: WebhookType | int = WebhookType.incoming
    source_guild: PartialWebhookGuild | None = None
    source_channel: PartialWebhookChannel | None = None

    @classmethod
    def from_url(cls, url: str, *, http: HTTPClient | None = None) -> Webhook:
        """Create a token-only webhook handle from a Fluxer webhook URL.

        The URL looks like `https://fluxer.com/api/v1/webhooks/<id>/<token>`. The
        handle only knows the ID and token; `guild_id`, `channel_id` and `user`
        are placeholders.

        Args:
            url: The full webhook URL, with an `http` or `https` scheme and no
                query string, fragment or credentials.
            http: The HTTP client to send requests with. Without one, the handle
                can't make requests. Its `api_url` must match the URL's API base,
                or requests raise `ValueError`.

        Returns:
            A webhook handle bound to the ID and token from the URL.

        Raises:
            ValueError: The URL isn't a valid Fluxer webhook URL.
        """
        parsed = urlparse(url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Invalid Fluxer webhook URL")
        path = [part for part in parsed.path.split("/") if part]
        try:
            index = path.index("webhooks")
            webhook_id = int(path[index + 1])
            token = unquote(path[index + 2])
            if len(path) != index + 3:
                raise ValueError("Unexpected webhook URL suffix")
        except (ValueError, IndexError) as exc:
            raise ValueError("Invalid Fluxer webhook URL") from exc

        return cls(
            id=webhook_id,
            guild_id=0,
            channel_id=0,
            user=None,
            name="Webhook",
            avatar_hash=None,
            token=token,
            _token_only=True,
            _url_base=f"{parsed.scheme}://{parsed.netloc}/" + "/".join(path[:index]),
            _http=http,
        )

    @classmethod
    def from_data(
        cls,
        data: dict[str, Any],
        http: HTTPClient | None = None,
        *,
        guild_id: int | None = None,
    ) -> Webhook:
        """Build a webhook from a Fluxer webhook object.

        Args:
            data: The webhook object (full or token form).
            http: HTTP client used for later requests.
            guild_id: Guild ID to use instead of the payload's `guild_id`.

        Returns:
            The parsed webhook.
        """
        return cls(
            id=int(data["id"]),
            guild_id=guild_id
            if guild_id is not None
            else int(data.get("guild_id") or 0),
            channel_id=int(data["channel_id"]),
            user=User.from_data(data["user"], http)
            if data.get("user") is not None
            else None,
            name=data["name"],
            avatar_hash=data.get("avatar", None),
            token=data.get("token", ""),
            _token_only="user" not in data,
            _http=http,
            type=_webhook_type(data.get("type", 1)),
            source_guild=PartialWebhookGuild(
                id=int(source_guild["id"]),
                name=source_guild["name"],
                icon_hash=source_guild.get("icon"),
            )
            if isinstance(source_guild := data.get("source_guild"), dict)
            else None,
            source_channel=PartialWebhookChannel(
                id=int(source_channel["id"]), name=source_channel["name"]
            )
            if isinstance(source_channel := data.get("source_channel"), dict)
            else None,
        )

    async def edit(
        self,
        *,
        name: str | None = None,
        avatar: str | None | UnsetType = UNSET,
        channel_id: int | None = None,
    ) -> Webhook:
        """Edit this webhook.

        Only the fields you pass change. A token-only handle edits through the
        token and needs no permissions; otherwise you need Manage Webhooks.

        Args:
            name: The new default name, 1 to 80 characters.
            avatar: The new avatar as a base64 string or data URI. `None` removes
                it; omit it to keep the current avatar.
            channel_id: The ID of a channel in the same guild to move the webhook
                to. You need Manage Webhooks there too.

        Returns:
            The updated webhook. It keeps this handle's token when the response
            omits it.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: `channel_id` was passed to a token-only handle, which
                can't move channels, or the handle's URL belongs to another API
                than the bound client.
            Forbidden: You don't have permission to edit this webhook.
            NotFound: The webhook doesn't exist.
            HTTPException: Editing the webhook failed.

        Note:
            A channel follower webhook rejects any `avatar` change.
        """
        if not self._http:
            raise RuntimeError("Cannot edit webhook without HTTPClient")

        await self._validate_authority()
        if self._token_only:
            data = await self._http.modify_webhook_with_token(
                self.id,
                self.token,
                name=name,
                avatar=avatar,
                channel_id=channel_id,
            )
        else:
            data = await self._http.modify_webhook(
                self.id,
                name=name,
                avatar=avatar,
                channel_id=channel_id,
            )
        updated = Webhook.from_data(data, self._http)
        updated.token = updated.token or self.token
        updated._token_only = self._token_only
        updated._url_base = self._url_base
        return updated

    async def _validate_authority(self) -> None:
        if self._url_base is None or self._http is None:
            return
        # Circular import: fluxer.http imports fluxer.models, which imports this module.
        from ..http import HTTPClient  # noqa: PLC0415

        if isinstance(self._http, HTTPClient):
            await self._http._ensure_session()
            if self._http.api_url != self._url_base.rstrip("/"):
                raise ValueError(
                    "Webhook URL belongs to another API; bind a client with that api_url"
                )

    async def send(
        self,
        content: str | None = None,
        *,
        embeds: list[dict[str, Any]] | None = None,
        username: str | None = None,
        avatar_url: str | None = None,
        file: File | None = None,
        files: list[File] | None = None,
        wait: bool = False,
        allowed_mentions: Any | None = None,
        message_reference: Any | None = None,
        flags: int | None = None,
        nonce: str | int | None = None,
        favorite_meme_id: int | str | None = None,
        sticker_ids: list[int | str] | None = None,
        tts: bool | None = None,
        thread: Any | None = None,
        thread_name: str | None = None,
        applied_tags: Sequence[ForumTag | int] | None = None,
    ) -> WebhookMessage | None:
        """Send a message with this webhook.

        In a forum or media channel, pass `thread` to post in an existing post or
        `thread_name` (and optionally `applied_tags`) to create one; one of them
        is required there.

        Args:
            content: The message text.
            embeds: Embeds to send, as embed dicts, up to the instance's
                `max_embeds_per_message` limit (default 10).
            username: A name to post this message under instead of the webhook's
                name, 1 to 80 characters.
            avatar_url: An `http` or `https` image URL to use as the avatar for
                this message only. Fluxer skips it when it can't be fetched.
            file: A file to upload. Ignored when `files` is also given.
            files: Files to upload, in order.
            wait: Whether to wait for Fluxer to create the message and return it.
            allowed_mentions: Which mentions notify. When omitted, the client's
                default applies; with no default, Fluxer notifies nobody.
            message_reference: A reply or forward reference to a message in the
                webhook's channel (or in `thread`).
            flags: Message flags as a raw integer.
            nonce: A client-generated identifier, 1 to 32 characters. Repeating
                a nonce within five minutes returns the first message instead of
                creating a new one.
            favorite_meme_id: Accepted by Fluxer, but webhook messages never
                attach a favorite meme.
            sticker_ids: IDs of up to 3 stickers to send.
            tts: Accepted by Fluxer, but webhook messages are never
                text-to-speech.
            thread: A thread (or thread ID) in the webhook's channel to post in.
            thread_name: The name of a new forum post, 1 to 100 characters. Only
                for a webhook in a forum or media channel.
            applied_tags: Tags (or tag IDs) for a new forum post, at most 5.

        Returns:
            The created message when `wait` is `True`, otherwise `None`.

        Raises:
            TypeError: Both `thread` and `thread_name` were given.
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            NotFound: The webhook doesn't exist, or `thread` isn't a thread in
                the webhook's channel.
            HTTPException: Sending the message failed, for example because it
                was empty or a forum needs a tag.
        """
        if thread is not None and thread_name is not None:
            raise TypeError("pass either thread or thread_name, not both")
        if not self._http:
            raise RuntimeError("Cannot send with webhook without HTTPClient")

        file_list: list[dict[str, Any]] | None = None
        if file is not None:
            file_list = [file.to_dict()]
        elif files is not None:
            file_list = [f.to_dict() for f in files]

        await self._validate_authority()
        data = await self._http.execute_webhook(
            self.id,
            self.token,
            content=content,
            embeds=embeds,
            username=username,
            avatar_url=avatar_url,
            wait=wait,
            files=file_list,
            allowed_mentions=allowed_mentions,
            message_reference=message_reference,
            flags=flags,
            nonce=nonce,
            favorite_meme_id=favorite_meme_id,
            sticker_ids=sticker_ids,
            tts=tts,
            thread_id=_snowflake(thread),
            thread_name=thread_name,
            applied_tags=[str(getattr(tag, "id", tag)) for tag in applied_tags]
            if applied_tags is not None
            else None,
        )
        if data is not None:
            message = _snapshot(
                WebhookMessage.from_data,
                data,
                self._http,
                webhook_id=self.id,
                token=self.token,
            )
            if thread is not None or thread_name is not None:
                message._thread_id = message.channel_id
            return message
        return None

    async def fetch_message(
        self, message_id: int | str, /, *, thread: Any | None = None
    ) -> WebhookMessage:
        """Fetch a message this webhook posted.

        Args:
            message_id: The ID of the message.
            thread: The thread (or thread ID) the message is in, when it isn't
                in the webhook's channel.

        Returns:
            The message.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            Forbidden: The message wasn't posted by this webhook.
            NotFound: The message isn't in the webhook's channel or `thread`.
            HTTPException: Fetching the message failed.
        """
        if not self._http:
            raise RuntimeError("Cannot fetch webhook message without HTTPClient")
        await self._validate_authority()
        thread_id = _snowflake(thread)
        data = await self._http.get_webhook_message(
            self.id, self.token, message_id, thread_id=thread_id
        )
        message = _snapshot(
            WebhookMessage.from_data,
            data,
            self._http,
            webhook_id=self.id,
            token=self.token,
        )
        message._thread_id = thread_id
        return message

    async def edit_message(
        self,
        message_id: int | str,
        *,
        content: str | None | UnsetType = UNSET,
        embeds: list[dict[str, Any]] | None = None,
        allowed_mentions: Any | None | UnsetType = UNSET,
        flags: int | None = None,
        thread: Any | None = None,
    ) -> WebhookMessage:
        """Edit a message this webhook posted.

        Only the fields you pass change.

        Args:
            message_id: The ID of the message.
            content: The new text. `None` removes it; omit it to keep the
                current text.
            embeds: The new embeds, as embed dicts. An empty list removes them
                all; `None` keeps the current ones.
            allowed_mentions: Which mentions notify. Fluxer ignores this on
                edits and keeps the original mentions.
            flags: The new message flags as a raw integer.
            thread: The thread (or thread ID) the message is in, when it isn't
                in the webhook's channel.

        Returns:
            The edited message.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            Forbidden: The message wasn't posted by this webhook.
            NotFound: The message isn't in the webhook's channel or `thread`.
            HTTPException: Editing the message failed, for example because
                nothing would be left in it or its thread is archived or locked.

        Note:
            Forwards can't be edited.
        """
        if not self._http:
            raise RuntimeError("Cannot edit webhook message without HTTPClient")
        payload: dict[str, Any] = {}
        if not isinstance(content, UnsetType):
            payload["content"] = content
        if embeds is not None:
            payload["embeds"] = embeds
        if not isinstance(allowed_mentions, UnsetType):
            payload["allowed_mentions"] = allowed_mentions
        if flags is not None:
            payload["flags"] = flags

        await self._validate_authority()
        thread_id = _snowflake(thread)
        if thread_id is not None:
            payload["thread_id"] = thread_id
        data = await self._http.edit_webhook_message(
            self.id,
            self.token,
            message_id,
            **payload,
        )
        message = _snapshot(
            WebhookMessage.from_data,
            data,
            self._http,
            webhook_id=self.id,
            token=self.token,
        )
        message._thread_id = thread_id
        return message

    async def delete_message(
        self, message_id: int | str, /, *, thread: Any | None = None
    ) -> None:
        """Delete a message this webhook posted.

        Args:
            message_id: The ID of the message.
            thread: The thread (or thread ID) the message is in, when it isn't
                in the webhook's channel.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            Forbidden: The message wasn't posted by this webhook.
            NotFound: The message isn't in the webhook's channel or `thread`.
            HTTPException: Deleting the message failed.
        """
        if not self._http:
            raise RuntimeError("Cannot delete webhook message without HTTPClient")
        await self._validate_authority()
        thread_id = _snowflake(thread)
        extra = {"thread_id": thread_id} if thread_id is not None else {}
        await self._http.delete_webhook_message(
            self.id, self.token, message_id, **extra
        )

    async def execute_github(
        self,
        payload: dict[str, Any],
        *,
        event: str | None = None,
        delivery: str | None = None,
        thread: Any | None = None,
    ) -> None:
        """Execute this webhook with a GitHub event payload.

        Fluxer posts one embed for the event under the name "GitHub". This is
        the same route you'd give GitHub as a webhook payload URL. Mentions in
        GitHub text never notify anyone.

        Args:
            payload: The GitHub webhook body, as GitHub sends it.
            event: The GitHub event type, sent as the `X-GitHub-Event` header.
            delivery: The GitHub delivery ID, sent as the `X-GitHub-Delivery`
                header. A repeat within 24 hours posts nothing.
            thread: The thread (or thread ID) to post in; required for a forum
                or media webhook.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            NotFound: The webhook doesn't exist.
            HTTPException: The request failed, for example a forum or media
                webhook without `thread`.

        Note:
            Fluxer accepts the callback even when the event posts nothing.
        """
        if not self._http:
            raise RuntimeError("Cannot execute webhook without HTTPClient")
        await self._validate_authority()
        return await self._http.execute_github_webhook(
            self.id,
            self.token,
            payload,
            event=event,
            delivery=delivery,
            thread_id=_snowflake(thread),
        )

    async def execute_instatus(self, payload: dict[str, Any]) -> None:
        """Execute this webhook with an Instatus payload.

        Fluxer posts one embed for the incident, maintenance or component
        update under the name "Instatus". A repeat of the same update within
        24 hours posts nothing.

        Args:
            payload: The Instatus webhook body, as Instatus sends it.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            NotFound: The webhook doesn't exist.
            HTTPException: The request failed, for example because the webhook
                is in a forum or media channel, which Instatus callbacks don't
                support.
        """
        if not self._http:
            raise RuntimeError("Cannot execute webhook without HTTPClient")
        await self._validate_authority()
        return await self._http.execute_instatus_webhook(self.id, self.token, payload)

    async def execute_slack(
        self, payload: dict[str, Any], *, thread: Any | None = None
    ) -> str:
        """Execute this webhook with a Slack incoming webhook payload.

        Fluxer turns each Slack attachment into an embed. Mentions never notify
        anyone, and a repeated callback posts again.

        Args:
            payload: The Slack incoming webhook body (`text`, `username`,
                `icon_url`, `attachments`).
            thread: The thread (or thread ID) to post in; required for a forum
                or media webhook.

        Returns:
            The response text, `"ok"` when the message was created.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            NotFound: The webhook doesn't exist.
            HTTPException: The request failed, for example because there was no
                text and no attachment became an embed.
        """
        if not self._http:
            raise RuntimeError("Cannot execute webhook without HTTPClient")
        await self._validate_authority()
        return await self._http.execute_slack_webhook(
            self.id, self.token, payload, thread_id=_snowflake(thread)
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Delete this webhook.

        A token-only handle deletes through the token and needs no permissions;
        otherwise you need Manage Webhooks.

        Args:
            reason: The reason shown in the audit log. Ignored for a token-only
                handle.

        Raises:
            RuntimeError: The webhook isn't bound to an HTTP client.
            ValueError: The handle's URL belongs to another API than the bound
                client.
            Forbidden: You don't have permission to delete this webhook.
            NotFound: The webhook doesn't exist.
            HTTPException: Deleting the webhook failed.
        """
        if not self._http:
            raise RuntimeError("Cannot delete webhook without HTTPClient")

        await self._validate_authority()
        if self._token_only:
            await self._http.delete_webhook_with_token(self.id, self.token)
        else:
            await self._http.delete_webhook(self.id, reason=reason)


__all__ = ("WebhookMessage", "Webhook", "PartialWebhookGuild", "PartialWebhookChannel")
