---
icon: lucide/webhook
---

# Webhooks

Webhooks post messages into a channel without a bot connection.

See also: [Webhooks](../guide/webhooks.md) in the guide.

::: fluxer.Webhook

::: fluxer.WebhookMessage

::: fluxer.models.webhook.PartialWebhookGuild

::: fluxer.models.webhook.PartialWebhookChannel

## Adapters

!!! warning "Not supported"
    fluxer.py webhooks are always async and use the client's own HTTP session.
    These adapter classes only exist so old imports keep working.

::: fluxer.webhook.WebhookAdapter

::: fluxer.webhook.AsyncWebhookAdapter

::: fluxer.webhook.RequestsWebhookAdapter
