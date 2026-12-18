---
icon: lucide/triangle-alert
---

# Exceptions

Every exception the library raises derives from [`FluxerException`][fluxer.FluxerException]. Command errors are on the [Command errors](ext/commands/errors.md) page.

See also: [Exceptions](../guide/overview.md#exceptions) in the library overview, and [Errors](../ext/commands/errors.md) in the commands guide.

## Hierarchy

- [`Exception`][Exception]
    - [`FluxerException`][fluxer.FluxerException]
        - [`HTTPException`][fluxer.HTTPException]
            - [`BadRequest`][fluxer.BadRequest]
            - [`Unauthorized`][fluxer.Unauthorized]
            - [`Forbidden`][fluxer.Forbidden]
            - [`NotFound`][fluxer.NotFound]
            - [`RateLimited`][fluxer.RateLimited]
        - [`LoginFailure`][fluxer.LoginFailure]
        - [`GatewayException`][fluxer.GatewayException]
            - [`GatewayNotConnected`][fluxer.GatewayNotConnected]
            - [`ReconnectRequested`][fluxer.errors.ReconnectRequested]
            - [`SessionInvalid`][fluxer.errors.SessionInvalid]
        - [`CommandError`][fluxer.ext.commands.CommandError] and the other [command errors](ext/commands/errors.md)

## Classes

::: fluxer.FluxerException

::: fluxer.HTTPException

::: fluxer.BadRequest

::: fluxer.Unauthorized

::: fluxer.Forbidden

::: fluxer.NotFound

::: fluxer.RateLimited

::: fluxer.LoginFailure

::: fluxer.GatewayException

::: fluxer.GatewayNotConnected

::: fluxer.errors.ReconnectRequested

::: fluxer.errors.SessionInvalid
