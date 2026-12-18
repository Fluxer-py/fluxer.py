---
icon: lucide/list
---

# Enumerations

Enums used across the library. Most are `IntEnum`s, so they compare equal to the raw values Fluxer sends.

!!! warning "`Intents` does nothing"
    Fluxer has no gateway intents. `Intents` only exists so old imports keep working.
    To receive fewer events, pass `ignored_events=` to [Client][fluxer.Client].

::: fluxer.ChannelType

::: fluxer.MessageType

::: fluxer.MessageReferenceType

::: fluxer.WebhookType

::: fluxer.ForumLayoutType

::: fluxer.ForumOrderType

::: fluxer.Status

::: fluxer.GatewayOpcode

::: fluxer.GatewayCloseCode

::: fluxer.Intents
