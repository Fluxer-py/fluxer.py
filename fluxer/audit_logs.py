"""Guild audit log models: the log page, its entries, their changes and options."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .models.user import User

if TYPE_CHECKING:
    from .http import HTTPClient


def _int(value: Any) -> int | None:
    """Convert a snowflake or numeric string, keeping None and non-numeric values out."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@dataclass(slots=True)
class AuditLogChange:
    """One field an audited action changed, with its value on each side.

    ``old_value`` and ``new_value`` are deliberately untyped: their shape
    depends on ``key`` (see "Change fields" in Fluxer's guild audit log
    documentation), and they are passed through exactly as Fluxer sent them.
    A value is one of:

    - ``str``: text, and every snowflake or permission mask, which Fluxer
      sends as a decimal string (``"1234567890"``), never as an int.
    - ``int`` or ``float``: bounded numbers such as positions or colours.
    - ``bool``.
    - ``None``: the field was explicitly null on that side.
    - ``list[str]`` or ``list[int]``: for example a member's ``roles``.
    - ``dict`` with ``"added"`` and ``"removed"`` lists of strings: only for
      the ``permissions_diff`` key of a role update, which has ``new_value``
      alone.

    A creation has only ``new_value``, a deletion only ``old_value``, and a
    modification both. A side that was absent is also `None` here, so use
    `has_old_value` and `has_new_value` to tell "absent" from "explicitly
    null". An update lists only fields whose value differs.

    Attributes:
        key: The name of the changed field, from the change fields of the
            target entity, such as `"name"` or `"roles"`.
        old_value: The value before the action, or `None` when absent or null.
        new_value: The value after the action, or `None` when absent or null.
        raw_data: The audit log change object. Hidden from `repr()`.
    """

    key: str
    old_value: Any = None
    new_value: Any = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def has_old_value(self) -> bool:
        """Whether the payload included `old_value`, possibly as null.

        `False` for a creation, which records only the new value.
        """
        return "old_value" in self.raw_data

    @property
    def has_new_value(self) -> bool:
        """Whether the payload included `new_value`, possibly as null.

        `False` for a deletion, which records only the old value.
        """
        return "new_value" in self.raw_data

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AuditLogChange:
        """Build a change from a Fluxer audit log change object.

        Args:
            data: The audit log change object.

        Returns:
            The parsed change, with values passed through unchanged.
        """
        return cls(
            key=data.get("key", ""),
            old_value=data.get("old_value"),
            new_value=data.get("new_value"),
            raw_data=dict(data),
        )


@dataclass(slots=True)
class AuditLogOptions:
    """Action-specific details of an audit log entry.

    You get this from `AuditLogEntry.options`. Each action records only the
    options Fluxer lists for it; every other field is `None`.

    Attributes:
        channel_id: The ID of the channel the action concerns.
        count: The number of entities the action affected.
        delete_member_days: The whole days of messages a ban deleted. Only on
            older ban entries, which have no `delete_message_seconds`.
        delete_message_seconds: The seconds of messages a ban deleted, present
            when positive.
        id: The ID of the role or member a permission overwrite applies to.
        integration_type: The integration type. Fluxer never records it.
        message_id: The ID of the message the action concerns.
        members_removed: The number of memberships the action removed. Fluxer
            never records it.
        role_name: The name of the role when the entry was written.
        type: The channel type, permission overwrite type or webhook type,
            depending on the action.
        inviter_id: The ID of the user who created the invite.
        max_age: The invite lifetime in seconds.
        max_uses: The maximum use count of the invite.
        temporary: Whether the invite or bot membership is temporary.
        uses: The invite use count. Fluxer never records it.
        raw_data: The audit log options object. Hidden from `repr()`.
    """

    channel_id: int | None = None
    count: int | None = None
    delete_member_days: int | None = None
    delete_message_seconds: int | None = None
    id: int | None = None
    integration_type: int | None = None
    message_id: int | None = None
    members_removed: int | None = None
    role_name: str | None = None
    type: int | None = None
    inviter_id: int | None = None
    max_age: int | None = None
    max_uses: int | None = None
    temporary: bool | None = None
    uses: int | None = None
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AuditLogOptions:
        """Build options from a Fluxer audit log options object.

        Args:
            data: The audit log options object.

        Returns:
            The parsed options.
        """
        return cls(
            channel_id=_int(data.get("channel_id")),
            count=_int(data.get("count")),
            delete_member_days=_int(data.get("delete_member_days")),
            delete_message_seconds=_int(data.get("delete_message_seconds")),
            id=_int(data.get("id")),
            integration_type=_int(data.get("integration_type")),
            message_id=_int(data.get("message_id")),
            members_removed=_int(data.get("members_removed")),
            role_name=data.get("role_name"),
            type=_int(data.get("type")),
            inviter_id=_int(data.get("inviter_id")),
            max_age=_int(data.get("max_age")),
            max_uses=_int(data.get("max_uses")),
            temporary=data.get("temporary"),
            uses=_int(data.get("uses")),
            raw_data=dict(data),
        )


@dataclass(slots=True)
class AuditLogWebhook:
    """A webhook that audit log entries target, without its token.

    You get these from `AuditLog.webhooks`, which lists only webhooks that still
    exist.

    Attributes:
        id: The ID of the webhook.
        type: The webhook type as a raw integer: `1` incoming, `2` channel
            follower.
        guild_id: The ID of the guild the webhook is in, or `None`.
        channel_id: The ID of the channel the webhook posts to, or `None`.
        name: The name the webhook posts under.
        avatar_hash: The hash of the webhook's avatar, or `None`.
    """

    id: int
    type: int = 0
    guild_id: int | None = None
    channel_id: int | None = None
    name: str = ""
    avatar_hash: str | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> AuditLogWebhook:
        """Build a webhook from a Fluxer audit log webhook object.

        Args:
            data: The audit log webhook object.

        Returns:
            The parsed webhook.
        """
        return cls(
            id=int(data["id"]),
            type=data.get("type", 0),
            guild_id=_int(data.get("guild_id")),
            channel_id=_int(data.get("channel_id")),
            name=data.get("name", ""),
            avatar_hash=data.get("avatar_hash", data.get("avatar")),
        )


@dataclass(slots=True)
class AuditLogEntry:
    """One change to a guild, recorded in its audit log.

    You get these from `AuditLog.entries` (via `Guild.audit_logs()`) and the
    `on_audit_log_entry_create` event.

    Attributes:
        id: The ID of the entry.
        action_type: The audit action as a raw integer (see "Audit actions" in
            Fluxer's guild audit log documentation), or `None` when the
            payload omits it.
        user_id: The ID of the user who did the action. `0` is the system user,
            for changes Fluxer made itself. `None` when the payload omits it.
        target_id: The ID of the affected entity as a string, the invite code
            for invite actions, or `None` (as for a message bulk delete).
        reason: The reason given for the action, or `None`.
        options: Action-specific details, or `None` when the action records
            none.
        changes: The fields the action changed. Empty when it changed none.
        raw_data: The entry payload. Hidden from `repr()`.
        guild_id: The ID of the guild the entry belongs to. Only set on entries
            from the `on_audit_log_entry_create` event; `None` otherwise.
    """

    id: int
    action_type: int | None = None
    user_id: int | None = None
    target_id: str | None = None
    reason: str | None = None
    options: AuditLogOptions | None = None
    changes: list[AuditLogChange] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)
    guild_id: int | None = None

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> "AuditLogEntry":
        """Build an entry from a Fluxer guild audit log entry object.

        Args:
            data: The audit log entry object, or a Guild Audit Log Entry Create
                payload.

        Returns:
            The parsed entry.
        """
        return cls(
            id=int(data["id"]),
            action_type=int(data["action_type"])
            if data.get("action_type") is not None
            else None,
            user_id=int(data["user_id"]) if data.get("user_id") else None,
            target_id=str(data["target_id"])
            if data.get("target_id") is not None
            else None,
            reason=data.get("reason"),
            options=AuditLogOptions.from_data(data["options"])
            if isinstance(data.get("options"), dict)
            else None,
            changes=[
                AuditLogChange.from_data(item) for item in data.get("changes", [])
            ],
            raw_data=data,
            guild_id=int(data["guild_id"]) if data.get("guild_id") else None,
        )


@dataclass(slots=True)
class AuditLog:
    """One page of a guild's audit log, from `Guild.audit_logs()`.

    Attributes:
        entries: The audit log entries on this page.
        users: Every user an entry was made by or refers to.
        webhooks: The webhooks that webhook entries target and that still exist.
        raw_data: The audit log response, including the `threads` list that
            fluxer.py doesn't model. Hidden from `repr()`.
    """

    entries: list[AuditLogEntry]
    users: list[User] = field(default_factory=list)
    webhooks: list[AuditLogWebhook] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_data(
        cls, data: dict[str, Any], http: HTTPClient | None = None
    ) -> "AuditLog":
        """Build an audit log page from a Fluxer guild audit log response.

        Args:
            data: The guild audit log response object.
            http: HTTP client bound to the referenced users.

        Returns:
            The parsed audit log page.
        """
        entries = data.get("audit_log_entries") or data.get("entries") or []
        return cls(
            entries=[AuditLogEntry.from_data(entry) for entry in entries],
            users=[User.from_data(item, http) for item in data.get("users", [])],
            webhooks=[
                AuditLogWebhook.from_data(item) for item in data.get("webhooks", [])
            ],
            raw_data=data,
        )


AuditLogDiff = AuditLogChange
AuditLogChanges = list[AuditLogChange]


__all__ = (
    "AuditLogEntry",
    "AuditLog",
    "AuditLogChange",
    "AuditLogOptions",
    "AuditLogWebhook",
    "AuditLogDiff",
    "AuditLogChanges",
)
