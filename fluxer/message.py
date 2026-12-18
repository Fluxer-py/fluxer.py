"""Re-exports `Message`, `PartialMessage`, `Attachment` and related message models.

The related models are the message reference and snapshot classes.
"""

from __future__ import annotations

from .models.attachment import Attachment
from .models.message import (
    CrosspostSourceGuild,
    DeletedReferencedMessage,
    Message,
    MessageReference,
    MessageSnapshot,
    PartialMessage,
)

__all__ = (
    "Attachment",
    "Message",
    "MessageReference",
    "MessageSnapshot",
    "DeletedReferencedMessage",
    "CrosspostSourceGuild",
    "PartialMessage",
)
