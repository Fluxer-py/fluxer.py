"""Exceptions raised by the command framework and the extension loader."""

from __future__ import annotations

from ...errors import FluxerException


class CommandError(FluxerException):
    """The base class for every error the command framework reports for a command.

    Errors raised while a command is being invoked are passed to the command's local
    error handler, the cog's `cog_command_error`, and finally the bot's
    `on_command_error` event.
    """

    pass


class ConversionError(CommandError):
    """A converter raised an exception that wasn't a `BadArgument`.

    The built-in converters raise `BadArgument` subclasses, and the command system
    currently wraps any other converter exception in `CommandInvokeError`, so this
    class is provided for your own code to raise.

    Attributes:
        converter: The converter that failed.
        original: The exception the converter raised.
    """

    def __init__(self, converter: object, original: Exception) -> None:
        """Create the error.

        Args:
            converter: The converter that failed.
            original: The exception the converter raised.
        """
        self.converter: object = converter
        self.original: Exception = original
        super().__init__(f"{converter!r} failed to convert: {original}")


class UserInputError(CommandError):
    """The base class for errors caused by what the user typed.

    Covers missing or malformed arguments and quoting mistakes.
    """

    pass


class CommandNotFound(CommandError):
    """The message started with a prefix but named no known command.

    The bot reports it to `on_command_error` when the first word after the prefix
    isn't a registered command or alias. A `Group` also raises it when the word after
    the group name isn't one of its subcommands and `invoke_without_command` is
    `False`.
    """

    pass


class MissingRequiredArgument(UserInputError):
    """A required command argument was not given.

    Raised while parsing arguments when the message runs out of text before a
    parameter without a default value.

    Attributes:
        param: The `inspect.Parameter` that has no value.
    """

    def __init__(self, param: object) -> None:
        """Create the error.

        Args:
            param: The `inspect.Parameter` that has no value.
        """
        self.param: object = param
        super().__init__(f"Missing required argument: {getattr(param, 'name', param)}")


class TooManyArguments(UserInputError):
    """The user passed more arguments than the command accepts.

    The command system currently ignores extra arguments and doesn't raise this; it
    is provided so your own code can.
    """

    pass


class BadArgument(UserInputError):
    """An argument could not be converted to the parameter's type.

    Raised by the converters and by annotation-based conversion (`int`, `float`,
    `Literal`, a callable type). Its subclasses say which lookup failed.
    """

    pass


class BadBoolArgument(BadArgument):
    """A `bool` argument was not a recognised yes/no word.

    Accepted values, case-insensitive: `yes`, `y`, `true`, `t`, `1`, `on`, `enable`
    and `no`, `n`, `false`, `f`, `0`, `off`, `disable`.
    """

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The text that could not be read as a boolean.
        """
        super().__init__(f"{argument!r} is not a recognised boolean option")


class RangeError(BadArgument):
    """A `Range` argument converted but was outside the allowed range.

    For `Range[str, ...]` the limits apply to the length of the text.

    Attributes:
        value: The converted value that was out of range: the number, or the text
            for a `str` range.
        minimum: The smallest allowed value (or length), or `None` for no minimum.
        maximum: The largest allowed value (or length), or `None` for no maximum.
    """

    def __init__(
        self,
        value: int | float | str,
        minimum: int | float | None,
        maximum: int | float | None,
    ) -> None:
        """Create the error.

        Args:
            value: The value that was out of range.
            minimum: The smallest allowed value, or `None`.
            maximum: The largest allowed value, or `None`.
        """
        self.value: int | float | str = value
        self.minimum: int | float | None = minimum
        self.maximum: int | float | None = maximum
        if minimum is not None and maximum is not None:
            limit = f"between {minimum} and {maximum}"
        elif minimum is not None:
            limit = f"at least {minimum}"
        else:
            limit = f"at most {maximum}"
        if isinstance(value, str):
            length = len(value)
            unit = "character" if length == 1 else "characters"
            message = f"Text must be {limit} characters long, got {length} {unit}"
        else:
            message = f"Value must be {limit}, got {value}"
        super().__init__(message)


class MemberNotFound(BadArgument):
    """`MemberConverter` could not fetch a guild member for the argument."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no member.
        """
        super().__init__(f"Member {argument!r} was not found")


class GuildNotFound(BadArgument):
    """`GuildConverter` could neither find the guild in the cache nor fetch it."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no guild.
        """
        super().__init__(f"Guild {argument!r} was not found")


class UserNotFound(BadArgument):
    """`UserConverter` could not fetch a user for the argument."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no user.
        """
        super().__init__(f"User {argument!r} was not found")


class MessageNotFound(BadArgument):
    """`MessageConverter` could not fetch the message from the invoking channel."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no message.
        """
        super().__init__(f"Message {argument!r} was not found")


class ChannelNotFound(BadArgument):
    """`TextChannelConverter` (or one of its aliases) could not fetch the channel."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no channel.
        """
        super().__init__(f"Channel {argument!r} was not found")


class ThreadNotFound(BadArgument):
    """`ThreadConverter` found no cached thread in the invoking guild.

    Also raised when the command is used outside a guild.

    Attributes:
        argument: The argument text that matched no thread.
    """

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no thread.
        """
        self.argument: str = argument
        super().__init__(f"Thread {argument!r} not found.")


class RoleNotFound(BadArgument):
    """`RoleConverter` found no role with that ID in the invoking guild."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no role.
        """
        super().__init__(f"Role {argument!r} was not found")


class EmojiNotFound(BadArgument):
    """`EmojiConverter` found no custom emoji with that ID in the invoking guild.

    Also raised when the command is used outside a guild.
    """

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The argument text that matched no emoji.
        """
        super().__init__(f"Emoji {argument!r} was not found")


class BadColourArgument(BadArgument):
    """`ColourConverter` could not parse the argument as a colour."""

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The text that is not a valid colour.
        """
        super().__init__(f"Colour {argument!r} is invalid")


class BadInviteArgument(BadArgument):
    """`InviteConverter` could not fetch an invite for the argument.

    The code doesn't exist, the invite expired, or its guild or channel is gone.

    Attributes:
        argument: The invite code or link that was given.
    """

    def __init__(self, argument: str) -> None:
        """Create the error.

        Args:
            argument: The invite code or link that matched no invite.
        """
        self.argument: str = argument
        super().__init__(f"Invite {argument!r} is invalid or expired")


class BadUnionArgument(UserInputError):
    """None of the types in a `Union` annotation could convert the argument.

    Each type is tried in order; this is raised when all of them fail with
    `BadArgument`. Unions that include `None` (`Optional`) never raise it: the
    parameter gets `None` instead.

    Attributes:
        param: The `inspect.Parameter` being converted, or `None` when
            `run_converter()` was called without one.
        converters: The types from the union, in the order they were tried.
        errors: The `BadArgument` raised by each type, in the same order.
    """

    def __init__(
        self, param: object, converters: tuple[object, ...], errors: list[Exception]
    ) -> None:
        """Create the error.

        Args:
            param: The parameter, or a label for it.
            converters: The types that were tried.
            errors: The error raised by each type.
        """
        self.param: object = param
        self.converters: tuple[object, ...] = converters
        self.errors: list[Exception] = errors
        names = ", ".join(
            getattr(converter, "__name__", repr(converter)) for converter in converters
        )
        super().__init__(
            f"Could not convert {getattr(param, 'name', param)} into any of: {names}"
        )


class ArgumentParsingError(UserInputError):
    """The base class for quoting errors found while splitting arguments."""

    pass


class UnexpectedQuoteError(ArgumentParsingError):
    """A quote mark appeared inside an unquoted argument.

    The argument parser currently accepts quotes inside words and doesn't raise
    this; it is provided so your own code can.

    Attributes:
        quote: The quote character that was found.
    """

    def __init__(self, quote: str) -> None:
        """Create the error.

        Args:
            quote: The quote character that was found.
        """
        self.quote: str = quote
        super().__init__(f"Unexpected quote mark {quote!r} in argument")


class InvalidEndOfQuotedStringError(ArgumentParsingError):
    """A closing quote was followed directly by a character other than whitespace.

    For example `"hello"world`.

    Attributes:
        char: The character found right after the closing quote.
    """

    def __init__(self, char: str) -> None:
        """Create the error.

        Args:
            char: The character found right after the closing quote.
        """
        self.char: str = char
        super().__init__(f"Expected space after closing quote but received {char!r}")


class ExpectedClosingQuoteError(ArgumentParsingError):
    """A quoted argument was never closed.

    Attributes:
        close_quote: The quote character that was expected.
    """

    def __init__(self, close_quote: str) -> None:
        """Create the error.

        Args:
            close_quote: The quote character that was expected.
        """
        self.close_quote: str = close_quote
        super().__init__(f"Expected closing quote {close_quote!r}")


class CheckFailure(CommandError):
    """A check prevented the command from running.

    Raised when a global check, a `check_once` check or a command check returns a
    false value. The built-in checks raise it too, except the permission checks,
    which raise `MissingPermissions`.
    """

    pass


class CheckAnyFailure(CheckFailure):
    """Every check passed to `check_any()` failed.

    `check_any()` currently raises a plain `CheckFailure` instead, so this class is
    provided for your own code to raise.

    Attributes:
        checks: The checks that failed.
        errors: The errors those checks raised.
    """

    def __init__(self, checks: list[object], errors: list[Exception]) -> None:
        """Create the error.

        Args:
            checks: The checks that failed.
            errors: The errors those checks raised.
        """
        self.checks: list[object] = checks
        self.errors: list[Exception] = errors
        super().__init__("All checks failed")


class DisabledCommand(CommandError):
    """The command was invoked while its `enabled` attribute is `False`."""

    pass


class CommandInvokeError(CommandError):
    """The command, a check or a hook raised an exception that isn't a `CommandError`.

    The original exception is kept in `original` and chained as `__cause__`.

    Attributes:
        original: The exception that was raised.
    """

    def __init__(self, original: Exception) -> None:
        """Create the error.

        Args:
            original: The exception that was raised.
        """
        self.original: Exception = original
        super().__init__(f"Command raised an exception: {original!r}")


class CommandOnCooldown(CommandError):
    """The command is on cooldown for this bucket.

    Raised by commands decorated with `cooldown()` once the bucket has used up its
    uses for the current window.

    Attributes:
        cooldown: The command's `CooldownMapping`. Unlike the equivalent, this is the
            mapping, not the individual `Cooldown` bucket.
        retry_after: Seconds until the command can be used again.
    """

    def __init__(self, cooldown: object, retry_after: float) -> None:
        """Create the error.

        Args:
            cooldown: The command's cooldown mapping.
            retry_after: Seconds until the command can be used again.
        """
        self.cooldown: object = cooldown
        self.retry_after: float = retry_after
        super().__init__(f"You are on cooldown. Try again in {retry_after:.2f}s")


class MaxConcurrencyReached(CommandError):
    """The command already has the most invocations allowed running in this bucket.

    Raised by commands decorated with `max_concurrency(..., wait=False)`.
    """

    pass


class NotOwner(CheckFailure):
    """The author is not an owner of the bot.

    `is_owner()` currently raises a plain `CheckFailure` instead, so this class is
    provided for your own checks to raise.
    """

    pass


class MissingRole(CheckFailure):
    """The author lacks a required role.

    `has_role()` currently raises a plain `CheckFailure` instead, so this class is
    provided for your own checks to raise.
    """

    pass


class MissingAnyRole(CheckFailure):
    """The author has none of the listed roles.

    `has_any_role()` currently raises a plain `CheckFailure` instead, so this class
    is provided for your own checks to raise.
    """

    pass


class MissingPermissions(CheckFailure):
    """The member is missing permissions that a permission check requires.

    Raised by `has_permissions()`, `has_guild_permissions()`, and also by
    `bot_has_permissions()` and `bot_has_guild_permissions()` when the bot is the one
    missing them.

    Attributes:
        missing_permissions: The names of the failing permissions, as given to the
            check (for example `"manage_messages"`).
    """

    def __init__(self, missing_permissions: list[str]) -> None:
        """Create the error.

        Args:
            missing_permissions: The names of the failing permissions.
        """
        self.missing_permissions: list[str] = missing_permissions
        super().__init__("Missing permissions: " + ", ".join(missing_permissions))


class BotMissingPermissions(MissingPermissions):
    """The bot is missing permissions a check requires.

    `bot_has_permissions()` and `bot_has_guild_permissions()` currently raise
    `MissingPermissions` instead, so this class is provided for your own checks to
    raise.

    Attributes:
        missing_permissions: The names of the failing permissions.
    """

    pass


class BotMissingRole(MissingRole):
    """The bot lacks a required role.

    `bot_has_role()` currently raises a plain `CheckFailure` instead, so this class
    is provided for your own checks to raise.
    """

    pass


class BotMissingAnyRole(MissingAnyRole):
    """The bot has none of the listed roles.

    `bot_has_any_role()` currently raises a plain `CheckFailure` instead, so this
    class is provided for your own checks to raise.
    """

    pass


class NSFWChannelRequired(CheckFailure):
    """The command needs an NSFW channel.

    `is_nsfw()` currently raises a plain `CheckFailure` instead, so this class is
    provided for your own checks to raise.
    """

    pass


class NoPrivateMessage(CheckFailure):
    """The command can't be used in direct messages.

    `guild_only()` currently raises a plain `CheckFailure` instead, so this class is
    provided for your own checks to raise.
    """

    pass


class PrivateMessageOnly(CheckFailure):
    """The command can only be used in direct messages.

    `dm_only()` currently raises a plain `CheckFailure` instead, so this class is
    provided for your own checks to raise.
    """

    pass


class ExtensionError(FluxerException):
    """The base class for errors from loading, unloading or reloading an extension.

    Attributes:
        name: The extension's module name, as passed to `load_extension()`.
    """

    def __init__(self, message: str | None = None, *, name: str) -> None:
        """Create the error.

        Args:
            message: The error message. Defaults to a generic message naming the
                extension.
            name: The extension's module name.
        """
        self.name: str = name
        super().__init__(message or f"Extension {name!r} had an error")


class ExtensionAlreadyLoaded(ExtensionError):
    """`load_extension()` was called for an extension that is already loaded.

    Attributes:
        name: The extension's module name.
    """

    pass


class ExtensionNotLoaded(ExtensionError):
    """An extension that isn't loaded was unloaded or reloaded.

    Attributes:
        name: The extension's module name.
    """

    pass


class NoEntryPointError(ExtensionError):
    """The extension module has no `setup` function.

    Attributes:
        name: The extension's module name.
    """

    pass


class ExtensionFailed(ExtensionError):
    """The extension's `setup` function raised an exception.

    Anything `setup` registered before failing is removed again.

    Attributes:
        name: The extension's module name.
        original: The exception `setup` raised. Also chained as `__cause__`.
    """

    def __init__(self, name: str, original: Exception) -> None:
        """Create the error.

        Args:
            name: The extension's module name.
            original: The exception `setup` raised.
        """
        self.original: Exception = original
        super().__init__(f"Extension {name!r} raised an error: {original!r}", name=name)


class ExtensionNotFound(ExtensionError):
    """Importing the extension raised `ModuleNotFoundError`.

    This includes a missing import inside the extension module itself; check
    `__cause__` for the original error.

    Attributes:
        name: The extension's module name.
    """

    pass


class CommandRegistrationError(FluxerException):
    """A command name or alias is already taken.

    Raised by `add_command()`, `add_cog()` and when changing `case_insensitive`,
    naming both clashing callbacks and where they are defined. It is not a
    `CommandError`, so it isn't sent to `on_command_error`.
    """

    pass


__all__ = (
    "CommandError",
    "ConversionError",
    "UserInputError",
    "CommandNotFound",
    "MissingRequiredArgument",
    "TooManyArguments",
    "BadArgument",
    "BadBoolArgument",
    "RangeError",
    "MemberNotFound",
    "GuildNotFound",
    "UserNotFound",
    "MessageNotFound",
    "ChannelNotFound",
    "ThreadNotFound",
    "RoleNotFound",
    "EmojiNotFound",
    "BadColourArgument",
    "BadInviteArgument",
    "BadUnionArgument",
    "ArgumentParsingError",
    "UnexpectedQuoteError",
    "InvalidEndOfQuotedStringError",
    "ExpectedClosingQuoteError",
    "CheckFailure",
    "CheckAnyFailure",
    "DisabledCommand",
    "CommandInvokeError",
    "CommandOnCooldown",
    "MaxConcurrencyReached",
    "NotOwner",
    "MissingRole",
    "MissingAnyRole",
    "MissingPermissions",
    "BotMissingPermissions",
    "BotMissingRole",
    "BotMissingAnyRole",
    "NSFWChannelRequired",
    "NoPrivateMessage",
    "PrivateMessageOnly",
    "ExtensionError",
    "ExtensionAlreadyLoaded",
    "ExtensionNotLoaded",
    "NoEntryPointError",
    "ExtensionFailed",
    "ExtensionNotFound",
    "CommandRegistrationError",
)
