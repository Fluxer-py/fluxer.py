"""Re-exports the webhook models, plus placeholder adapter names.

Webhook requests are made by the async methods on `Webhook` itself. The adapter
classes only exist so imports written for older code keep working.
"""

from __future__ import annotations

from typing import Any

from .models.webhook import (
    PartialWebhookChannel,
    PartialWebhookGuild,
    Webhook,
    WebhookMessage,
)


class WebhookAdapter:
    """Placeholder base class kept so old adapter imports keep working.

    It does nothing. `Webhook` sends its requests through its own async methods, so
    there is no adapter to pass.
    """

    pass


class AsyncWebhookAdapter(WebhookAdapter):
    """Placeholder for the async adapter name; it has no behaviour of its own."""

    pass


class RequestsWebhookAdapter(WebhookAdapter):
    """Placeholder for the synchronous adapter name, which fluxer.py doesn't support.

    Creating one raises `RuntimeError`. Use the async methods on `Webhook` instead.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Always raise, since synchronous webhooks aren't supported.

        Args:
            *args: Ignored.
            **kwargs: Ignored.

        Raises:
            RuntimeError: Always.
        """
        raise RuntimeError(
            "Synchronous RequestsWebhookAdapter is unsupported; use async Webhook methods instead"
        )


__all__ = (
    "Webhook",
    "WebhookMessage",
    "PartialWebhookGuild",
    "PartialWebhookChannel",
    "WebhookAdapter",
    "AsyncWebhookAdapter",
    "RequestsWebhookAdapter",
)
