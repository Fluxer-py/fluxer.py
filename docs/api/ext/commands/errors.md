---
icon: lucide/circle-x
---

# Command errors

Errors raised while parsing, checking or running a command. They reach `on_command_error`.

See also: [Errors](../../../ext/commands/errors.md) in the guide.

## Hierarchy

- [`FluxerException`][fluxer.FluxerException]
    - [`CommandError`][fluxer.ext.commands.CommandError]
        - [`ConversionError`][fluxer.ext.commands.ConversionError]
        - [`UserInputError`][fluxer.ext.commands.UserInputError]
            - [`MissingRequiredArgument`][fluxer.ext.commands.MissingRequiredArgument]
            - [`TooManyArguments`][fluxer.ext.commands.TooManyArguments]
            - [`BadArgument`][fluxer.ext.commands.BadArgument]
                - [`MessageNotFound`][fluxer.ext.commands.MessageNotFound]
                - [`MemberNotFound`][fluxer.ext.commands.MemberNotFound]
                - [`GuildNotFound`][fluxer.ext.commands.GuildNotFound]
                - [`UserNotFound`][fluxer.ext.commands.UserNotFound]
                - [`ChannelNotFound`][fluxer.ext.commands.ChannelNotFound]
                - [`ThreadNotFound`][fluxer.ext.commands.ThreadNotFound]
                - [`RoleNotFound`][fluxer.ext.commands.RoleNotFound]
                - [`EmojiNotFound`][fluxer.ext.commands.EmojiNotFound]
                - [`BadColourArgument`][fluxer.ext.commands.BadColourArgument]
                - [`BadInviteArgument`][fluxer.ext.commands.BadInviteArgument]
                - [`BadBoolArgument`][fluxer.ext.commands.BadBoolArgument]
                - [`RangeError`][fluxer.ext.commands.RangeError]
            - [`BadUnionArgument`][fluxer.ext.commands.BadUnionArgument]
            - [`ArgumentParsingError`][fluxer.ext.commands.ArgumentParsingError]
                - [`UnexpectedQuoteError`][fluxer.ext.commands.UnexpectedQuoteError]
                - [`InvalidEndOfQuotedStringError`][fluxer.ext.commands.InvalidEndOfQuotedStringError]
                - [`ExpectedClosingQuoteError`][fluxer.ext.commands.ExpectedClosingQuoteError]
        - [`CommandNotFound`][fluxer.ext.commands.CommandNotFound]
        - [`CheckFailure`][fluxer.ext.commands.CheckFailure]
            - [`CheckAnyFailure`][fluxer.ext.commands.CheckAnyFailure]
            - [`PrivateMessageOnly`][fluxer.ext.commands.PrivateMessageOnly]
            - [`NoPrivateMessage`][fluxer.ext.commands.NoPrivateMessage]
            - [`NotOwner`][fluxer.ext.commands.NotOwner]
            - [`MissingRole`][fluxer.ext.commands.MissingRole]
                - [`BotMissingRole`][fluxer.ext.commands.BotMissingRole]
            - [`MissingAnyRole`][fluxer.ext.commands.MissingAnyRole]
                - [`BotMissingAnyRole`][fluxer.ext.commands.BotMissingAnyRole]
            - [`MissingPermissions`][fluxer.ext.commands.MissingPermissions]
                - [`BotMissingPermissions`][fluxer.ext.commands.BotMissingPermissions]
            - [`NSFWChannelRequired`][fluxer.ext.commands.NSFWChannelRequired]
        - [`DisabledCommand`][fluxer.ext.commands.DisabledCommand]
        - [`CommandInvokeError`][fluxer.ext.commands.CommandInvokeError]
        - [`CommandOnCooldown`][fluxer.ext.commands.CommandOnCooldown]
        - [`MaxConcurrencyReached`][fluxer.ext.commands.MaxConcurrencyReached]
    - [`ExtensionError`][fluxer.ext.commands.ExtensionError]
        - [`ExtensionAlreadyLoaded`][fluxer.ext.commands.ExtensionAlreadyLoaded]
        - [`ExtensionNotLoaded`][fluxer.ext.commands.ExtensionNotLoaded]
        - [`NoEntryPointError`][fluxer.ext.commands.NoEntryPointError]
        - [`ExtensionFailed`][fluxer.ext.commands.ExtensionFailed]
        - [`ExtensionNotFound`][fluxer.ext.commands.ExtensionNotFound]
    - [`CommandRegistrationError`][fluxer.ext.commands.CommandRegistrationError]

## Classes

::: fluxer.ext.commands.CommandError

::: fluxer.ext.commands.ConversionError

::: fluxer.ext.commands.UserInputError

::: fluxer.ext.commands.MissingRequiredArgument

::: fluxer.ext.commands.TooManyArguments

::: fluxer.ext.commands.BadArgument

::: fluxer.ext.commands.MessageNotFound

::: fluxer.ext.commands.MemberNotFound

::: fluxer.ext.commands.GuildNotFound

::: fluxer.ext.commands.UserNotFound

::: fluxer.ext.commands.ChannelNotFound

::: fluxer.ext.commands.ThreadNotFound

::: fluxer.ext.commands.RoleNotFound

::: fluxer.ext.commands.EmojiNotFound

::: fluxer.ext.commands.BadColourArgument

::: fluxer.ext.commands.BadInviteArgument

::: fluxer.ext.commands.BadBoolArgument

::: fluxer.ext.commands.RangeError

::: fluxer.ext.commands.BadUnionArgument

::: fluxer.ext.commands.ArgumentParsingError

::: fluxer.ext.commands.UnexpectedQuoteError

::: fluxer.ext.commands.InvalidEndOfQuotedStringError

::: fluxer.ext.commands.ExpectedClosingQuoteError

::: fluxer.ext.commands.CommandNotFound

::: fluxer.ext.commands.CheckFailure

::: fluxer.ext.commands.CheckAnyFailure

::: fluxer.ext.commands.PrivateMessageOnly

::: fluxer.ext.commands.NoPrivateMessage

::: fluxer.ext.commands.NotOwner

::: fluxer.ext.commands.MissingRole

::: fluxer.ext.commands.BotMissingRole

::: fluxer.ext.commands.MissingAnyRole

::: fluxer.ext.commands.BotMissingAnyRole

::: fluxer.ext.commands.MissingPermissions

::: fluxer.ext.commands.BotMissingPermissions

::: fluxer.ext.commands.NSFWChannelRequired

::: fluxer.ext.commands.DisabledCommand

::: fluxer.ext.commands.CommandInvokeError

::: fluxer.ext.commands.CommandOnCooldown

::: fluxer.ext.commands.MaxConcurrencyReached

::: fluxer.ext.commands.ExtensionError

::: fluxer.ext.commands.ExtensionAlreadyLoaded

::: fluxer.ext.commands.ExtensionNotLoaded

::: fluxer.ext.commands.NoEntryPointError

::: fluxer.ext.commands.ExtensionFailed

::: fluxer.ext.commands.ExtensionNotFound

::: fluxer.ext.commands.CommandRegistrationError
