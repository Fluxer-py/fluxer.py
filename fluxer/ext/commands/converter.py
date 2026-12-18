"""Argument converters that turn command argument text into Fluxer objects.

Annotate a command parameter with a model type (`GuildMember`, `Role`, ...) or a
converter class, and the matching converter runs on the argument.
"""

from __future__ import annotations

import inspect
import re
import types
from typing import Any, Literal, Union, get_args, get_origin

from ...models import (
    Channel,
    Emoji,
    Guild,
    GuildMember,
    Message,
    PartialEmoji,
    Role,
    User,
)
from ... import utils
from ...colour import Color, Colour
from ...invite import Invite
from .errors import (
    BadArgument,
    BadBoolArgument,
    BadColourArgument,
    BadInviteArgument,
    BadUnionArgument,
    ChannelNotFound,
    RangeError,
    EmojiNotFound,
    GuildNotFound,
    MemberNotFound,
    MessageNotFound,
    RoleNotFound,
    ThreadNotFound,
    UserNotFound,
)

_ID_REGEX = re.compile(r"^(?:<[@#&]!?(?P<mention_id>[0-9]+)>|(?P<id>[0-9]+))$")
# Custom emoji markup as Fluxer renders it: <:name:id>, or <a:name:id> if animated.
_CUSTOM_EMOJI_REGEX = re.compile(
    r"^<(?P<animated>a?):(?P<name>[^\s:<>]{1,32}):(?P<id>[0-9]+)>$"
)


def _parse_snowflake(argument: str) -> int:
    match = _ID_REGEX.match(argument.strip())
    if match is None:
        raise ValueError(f"Expected an ID, got {argument!r}")
    return int(match.group("mention_id") or match.group("id"))


class Converter:
    """The base class for custom argument converters.

    Subclass it and override `convert()`, then use the class (or an instance) as a
    parameter annotation. Raise `BadArgument` from `convert()` when the argument is
    invalid, so the error reaches `on_command_error` as a user-input error.
    """

    async def convert(self, ctx: Any, argument: str) -> Any:
        """Convert the argument. The base implementation returns it unchanged.

        Args:
            ctx: The invocation context.
            argument: The argument text to convert.

        Returns:
            The converted value.
        """
        return argument

    def __call__(self) -> None:
        """Do nothing. Being callable lets `typing` accept converter instances."""


class IDConverter(Converter):
    """Converts an argument to an integer ID.

    Accepts a bare ID (`123`) or a mention (`<@123>`, `<@!123>`, `<#123>`,
    `<@&123>`). The mention type isn't checked, so a role mention passed where a
    user is expected still yields its ID. The converters below build on it.
    """

    async def convert(self, ctx: Any, argument: str) -> Any:
        """Parse the ID from the argument.

        Args:
            ctx: The invocation context.
            argument: An ID or a mention.

        Returns:
            The ID, as an `int`.

        Raises:
            BadArgument: The argument is not an ID or mention.
        """
        try:
            return _parse_snowflake(argument)
        except ValueError as exc:
            raise BadArgument(f"Expected an ID, got {argument!r}") from exc


class UserConverter(IDConverter):
    """Converts an argument to a [User][fluxer.User].

    Lookup: the ID or mention is parsed, then the user is fetched with
    `Client.fetch_user()`. Names are not looked up and the cache is not used.
    """

    async def convert(self, ctx: Any, argument: str) -> User:
        """Fetch the user the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A user ID or mention.

        Returns:
            The fetched user.

        Raises:
            BadArgument: The argument is not an ID or mention.
            UserNotFound: Fetching the user failed.
        """
        user_id = await super().convert(ctx, argument)
        try:
            return await ctx.bot.fetch_user(str(user_id))
        except Exception as exc:
            raise UserNotFound(argument) from exc


class MemberConverter(IDConverter):
    """Converts an argument to a [GuildMember][fluxer.GuildMember] of the guild.

    Lookup: the ID or mention is parsed, then the member is fetched with
    `Guild.fetch_member()`. Names and nicknames are not looked up and the member
    cache is not used.
    """

    async def convert(self, ctx: Any, argument: str) -> GuildMember:
        """Fetch the guild member the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A user ID or mention.

        Returns:
            The fetched member.

        Raises:
            BadArgument: The command was used outside a guild, or the argument is not
                an ID or mention.
            MemberNotFound: Fetching the member failed.
        """
        if ctx.guild is None:
            raise BadArgument("Member conversion requires a guild")
        user_id = await super().convert(ctx, argument)
        try:
            return await ctx.guild.fetch_member(user_id)
        except Exception as exc:
            raise MemberNotFound(argument) from exc


class GuildConverter(IDConverter):
    """Converts an argument to a [Guild][fluxer.Guild].

    Lookup: the ID is parsed, then the guild is taken from the cache, falling back to
    `Client.fetch_guild()`. Names are not looked up.
    """

    async def convert(self, ctx: Any, argument: str) -> Guild:
        """Find the guild the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A guild ID.

        Returns:
            The guild.

        Raises:
            BadArgument: The argument is not an ID.
            GuildNotFound: The guild isn't cached and fetching it failed.
        """
        guild_id = await super().convert(ctx, argument)
        cached = ctx.bot.get_guild(guild_id)
        try:
            return cached or await ctx.bot.fetch_guild(str(guild_id))
        except Exception as exc:
            raise GuildNotFound(argument) from exc


class TextChannelConverter(IDConverter):
    """Converts an argument to a [Channel][fluxer.Channel].

    Lookup: the ID or `<#id>` mention is parsed, then the channel is fetched with
    `Client.fetch_channel()`. Names are not looked up, and the channel's type and
    guild are not checked. Fluxer has one channel model, so `VoiceChannelConverter`,
    `CategoryChannelConverter` and `ForumChannelConverter` are aliases of this class.
    """

    async def convert(self, ctx: Any, argument: str) -> Channel:
        """Fetch the channel the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A channel ID or mention.

        Returns:
            The fetched channel.

        Raises:
            BadArgument: The argument is not an ID or mention.
            ChannelNotFound: Fetching the channel failed.
        """
        channel_id = await super().convert(ctx, argument)
        try:
            return await ctx.bot.fetch_channel(str(channel_id))
        except Exception as exc:
            raise ChannelNotFound(argument) from exc


VoiceChannelConverter = TextChannelConverter
CategoryChannelConverter = TextChannelConverter
ForumChannelConverter = TextChannelConverter


class ThreadConverter(Converter):
    """Converts an argument to a cached thread of the invoking guild.

    Lookup: an ID or `<#id>` mention is looked up with `Guild.get_thread()`;
    anything else is matched against the exact names of the guild's cached threads.
    Only active threads are cached; archived threads leave the cache, so they can't
    be found.
    """

    async def convert(self, ctx: Any, argument: str) -> Channel:
        """Find the thread the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A thread ID, mention or exact name.

        Returns:
            The cached thread.

        Raises:
            ThreadNotFound: The command was used outside a guild, or no cached thread
                matched.
        """
        guild = ctx.guild
        if guild is None:
            raise ThreadNotFound(argument)
        match = _ID_REGEX.match(argument)
        if match is not None:
            thread = guild.get_thread(
                int(match.group("mention_id") or match.group("id"))
            )
        else:
            thread = next((t for t in guild.threads if t.name == argument), None)
        if thread is None:
            raise ThreadNotFound(argument)
        return thread


class RoleConverter(IDConverter):
    """Converts an argument to a [Role][fluxer.Role] of the invoking guild.

    Lookup: the ID or `<@&id>` mention is parsed, then the guild's roles are fetched
    with `Guild.fetch_roles()` and matched by ID. Names are not looked up.
    """

    async def convert(self, ctx: Any, argument: str) -> Role:
        """Find the role the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A role ID or mention.

        Returns:
            The role.

        Raises:
            BadArgument: The argument is not an ID or mention, or the command was used
                outside a guild.
            RoleNotFound: The guild has no role with that ID.
        """
        role_id = await super().convert(ctx, argument)
        if ctx.guild is None:
            raise BadArgument("Role conversion requires a guild")
        for role in await ctx.guild.fetch_roles():
            if role.id == role_id:
                return role
        raise RoleNotFound(argument)


class MessageConverter(Converter):
    """Converts an argument to a [Message][fluxer.Message] in the invoking channel.

    Lookup: the argument must be a plain message ID; the message is fetched from the
    channel the command was used in. Message links and `channel_id-message_id` pairs
    are not supported.
    """

    async def convert(self, ctx: Any, argument: str) -> Message:
        """Fetch the message the argument refers to.

        Args:
            ctx: The invocation context.
            argument: A message ID.

        Returns:
            The fetched message.

        Raises:
            BadArgument: The argument is not an integer.
            MessageNotFound: Fetching the message failed.
        """
        try:
            message_id = int(argument)
        except ValueError as exc:
            raise BadArgument(f"Expected a message ID, got {argument!r}") from exc
        try:
            return await ctx.channel.fetch_message(message_id)
        except Exception as exc:
            raise MessageNotFound(argument) from exc


class ColourConverter(Converter):
    """Converts an argument to a [Colour][fluxer.Colour].

    Accepts `#rrggbb`, `0xrrggbb`, a bare hex number such as `ff0000`, and
    `rgb(r, g, b)`. Colour names are not supported. `ColorConverter` is an alias.
    """

    async def convert(self, ctx: Any, argument: str) -> Colour:
        """Parse the colour in the argument.

        Args:
            ctx: The invocation context.
            argument: The colour text.

        Returns:
            The parsed colour.

        Raises:
            BadColourArgument: The text isn't in a supported format.
        """
        try:
            return Colour.from_str(argument)
        except ValueError as exc:
            raise BadColourArgument(argument) from exc


ColorConverter = ColourConverter


class EmojiConverter(IDConverter):
    """Converts an argument to a custom [Emoji][fluxer.Emoji] of the invoking guild.

    Accepts the emoji itself (`<:name:id>` or `<a:name:id>`), its ID, or its name.
    The guild's emojis are fetched with `Guild.fetch_emojis()` and matched by ID,
    or by name (case-sensitive) when the argument is neither markup nor an ID.
    """

    async def convert(self, ctx: Any, argument: str) -> Emoji:
        """Find the custom emoji the argument refers to.

        Args:
            ctx: The invocation context.
            argument: Emoji markup, an emoji ID or an emoji name.

        Returns:
            The emoji.

        Raises:
            EmojiNotFound: The command was used outside a guild, or the guild has no
                matching emoji.
        """
        argument = argument.strip()
        markup = _CUSTOM_EMOJI_REGEX.match(argument)
        emoji_id: int | None
        if markup is not None:
            emoji_id = int(markup.group("id"))
        elif argument.isdigit():
            emoji_id = int(argument)
        else:
            emoji_id = None
        if ctx.guild is None:
            raise EmojiNotFound(argument)
        for emoji in await ctx.guild.fetch_emojis():
            if emoji_id is not None and emoji.id == emoji_id:
                return emoji
            if emoji_id is None and emoji.name == argument:
                return emoji
        raise EmojiNotFound(argument)


class PartialEmojiConverter(Converter):
    """Converts an argument to a `PartialEmoji`.

    `<:name:id>` and `<a:name:id>` become a custom (or animated) partial emoji. Any
    other text that doesn't look like markup becomes a Unicode partial emoji with
    the text as its name; it isn't checked to be a real emoji. Nothing is fetched.
    """

    async def convert(self, ctx: Any, argument: str) -> PartialEmoji:
        """Build a partial emoji from the argument.

        Args:
            ctx: The invocation context.
            argument: Custom emoji markup or a Unicode emoji.

        Returns:
            The partial emoji.

        Raises:
            BadArgument: The argument looks like custom emoji markup (`<...>`) but
                isn't valid, for example `<:name:abc>`.
        """
        argument = argument.strip()
        markup = _CUSTOM_EMOJI_REGEX.match(argument)
        if markup is not None:
            return PartialEmoji(
                name=markup.group("name"),
                id=int(markup.group("id")),
                animated=bool(markup.group("animated")),
                _http=ctx.bot._http,
            )
        if argument.startswith("<") and argument.endswith(">"):
            raise BadArgument(f"{argument!r} is not valid custom emoji markup")
        return PartialEmoji(name=argument, id=None, animated=False)


class GameConverter(Converter):
    """Passes the argument through as a string.

    Kept for compatibility with code that annotates parameters with it.
    """

    async def convert(self, ctx: Any, argument: str) -> str:
        """Return the argument unchanged.

        Args:
            ctx: The invocation context.
            argument: The argument text.

        Returns:
            The argument text.
        """
        return argument


class InviteConverter(Converter):
    """Converts an invite code or link to an [Invite][fluxer.Invite].

    The invite is fetched with [Client.fetch_invite][fluxer.Client.fetch_invite],
    which doesn't use it up.
    """

    async def convert(self, ctx: Any, argument: str) -> Invite:
        """Fetch the invite the argument refers to.

        Args:
            ctx: The invocation context.
            argument: An invite code, or an invite link ending in the code.

        Returns:
            The invite.

        Raises:
            BadInviteArgument: The invite doesn't exist, has expired, or couldn't be
                fetched.
        """
        try:
            return await ctx.bot.fetch_invite(argument)
        except Exception as exc:
            raise BadInviteArgument(argument) from exc


class clean_content(Converter):
    """Converts an argument to text with mentions made harmless.

    User, role, `@everyone` and `@here` mentions get a zero-width space after the
    `@` so they no longer ping. Channel mentions are left alone. Mentions are not
    replaced with names.

    Attributes:
        escape_markdown: Whether Markdown characters are escaped.
        remove_markdown: Whether Markdown formatting is removed. Applied before
            `escape_markdown`.
    """

    def __init__(
        self, *, escape_markdown: bool = False, remove_markdown: bool = False
    ) -> None:
        """Configure the converter.

        Args:
            escape_markdown: Escape Markdown characters so they show literally.
            remove_markdown: Strip Markdown formatting from the text.
        """
        self.escape_markdown: bool = escape_markdown
        self.remove_markdown: bool = remove_markdown

    async def convert(self, ctx: Any, argument: str) -> str:
        """Clean the argument.

        Args:
            ctx: The invocation context.
            argument: The argument text.

        Returns:
            The cleaned text.
        """
        if self.remove_markdown:
            argument = utils.remove_markdown(argument)
        if self.escape_markdown:
            argument = utils.escape_markdown(argument)
        return utils.escape_mentions(argument)


class _Greedy:
    def __init__(self, converter: Any) -> None:
        self.converter: Any = converter

    def __call__(self) -> None:
        """Do nothing. Being callable lets `typing` accept the marker in hints."""


class Greedy:
    """Collects as many consecutive arguments as convert successfully.

    Annotate a parameter as `Greedy[T]` to receive a list of `T`. Arguments are
    converted one by one until one fails (or the message ends); the failed argument
    is left for the next parameter. The list may be empty.

    ```python
    @bot.command()
    async def ban(ctx, members: commands.Greedy[fluxer.GuildMember], *, reason=None):
        ...
    ```
    """

    def __class_getitem__(cls, converter: Any) -> _Greedy:
        """Create the greedy marker for `converter`.

        Args:
            converter: The type or converter applied to each argument.

        Returns:
            An internal marker the argument parser recognises.
        """
        return _Greedy(converter)


class Range(Converter):
    """Limits a number to a range, or text to a length range.

    Annotate a parameter as `Range[type, minimum, maximum]`, where `type` is `int`,
    `float` or `str`. Either limit can be `None`, and leaving out `maximum` means
    there is none:

    - `Range[int, 1, 10]`: a whole number from 1 to 10.
    - `Range[int, 10]`: a whole number of at least 10.
    - `Range[float, None, 1.0]`: a number of at most 1.0.
    - `Range[str, 3, 20]`: text from 3 to 20 characters long.

    Both limits are inclusive. The argument is converted to `type` first, which
    raises `BadArgument` when it isn't a number; a value outside the range raises
    `RangeError`. Type checkers see the annotation as plain `type`. This works
    like the equivalent.

    ```python
    @bot.command()
    async def roll(ctx, sides: commands.Range[int, 2, 100] = 6):
        await ctx.send(str(random.randint(1, sides)))
    ```

    Attributes:
        annotation: The type the argument is converted to: `int`, `float` or `str`.
        min: The smallest allowed value (the shortest length for `str`), or `None`.
        max: The largest allowed value (the longest length for `str`), or `None`.
    """

    def __init__(
        self,
        *,
        annotation: type,
        min: int | float | None = None,
        max: int | float | None = None,
    ) -> None:
        """Create a range converter. `Range[...]` is the usual way to make one.

        Args:
            annotation: `int`, `float` or `str`.
            min: The smallest allowed value or length, or `None`.
            max: The largest allowed value or length, or `None`.

        Raises:
            TypeError: `annotation` isn't `int`, `float` or `str`, or `min` is
                larger than `max`.
        """
        if annotation not in (int, float, str):
            raise TypeError(f"Range type must be int, float or str, not {annotation!r}")
        if min is not None and max is not None and min > max:
            raise TypeError(f"Range minimum {min} is larger than its maximum {max}")
        self.annotation: type = annotation
        self.min: int | float | None = min
        self.max: int | float | None = max

    def __class_getitem__(cls, params: Any) -> Range:
        """Create the converter from `Range[type, min]` or `Range[type, min, max]`.

        Args:
            params: The type and one or two limits.

        Returns:
            The converter used as the annotation.

        Raises:
            TypeError: The parameters don't match one of the forms above, both
                limits are `None`, the two limits have different types, or the
                type isn't `int`, `float` or `str`.
        """
        if not isinstance(params, tuple) or len(params) not in (2, 3):
            raise TypeError(
                "Range takes a type and one or two limits, such as Range[int, 1, 10]"
            )
        annotation, minimum, maximum = (*params, None)[:3]
        if minimum is None and maximum is None:
            raise TypeError("Range needs at least one limit")
        if (
            minimum is not None
            and maximum is not None
            and type(minimum) is not type(maximum)
        ):
            raise TypeError("Range limits must both be the same type")
        if annotation not in (int, float, str):
            raise TypeError(f"Range type must be int, float or str, not {annotation!r}")
        # Lengths of text are whole numbers; float ranges compare as floats.
        number = float if annotation is float else int
        return cls(
            annotation=annotation,
            min=None if minimum is None else number(minimum),
            max=None if maximum is None else number(maximum),
        )

    async def convert(self, ctx: Any, argument: str) -> int | float | str:
        """Convert the argument to the range's type and check the limits.

        Args:
            ctx: The invocation context.
            argument: The argument text.

        Returns:
            The converted number, or the text unchanged for a `str` range.

        Raises:
            BadArgument: The argument isn't a valid number.
            RangeError: The value, or the text's length, is outside the limits.
        """
        value = await run_converter(ctx, self.annotation, argument)
        measured = len(value) if isinstance(value, str) else value
        if (self.min is not None and measured < self.min) or (
            self.max is not None and measured > self.max
        ):
            raise RangeError(value, self.min, self.max)
        return value

    def __or__(self, other: Any) -> Any:
        """Build `Range[...] | other`, such as `Range[int, 1, 5] | None`."""
        return Union[self, other]

    def __ror__(self, other: Any) -> Any:
        """Build `other | Range[...]`, such as `None | Range[int, 1, 5]`."""
        return Union[other, self]

    def __repr__(self) -> str:
        """Show the range as it would be written, such as `Range[int, 1, 10]`."""
        return f"Range[{self.annotation.__name__}, {self.min}, {self.max}]"


# Model classes usable as annotations, and the converter each one runs.
_MODEL_CONVERTERS: dict[type, type[Converter]] = {
    User: UserConverter,
    GuildMember: MemberConverter,
    Guild: GuildConverter,
    Channel: TextChannelConverter,
    Role: RoleConverter,
    Message: MessageConverter,
    Invite: InviteConverter,
    Colour: ColourConverter,
    Emoji: EmojiConverter,
    PartialEmoji: PartialEmojiConverter,
}

# Annotation strings (from `from __future__ import annotations` or quotes) that
# name a common type.
_NAMED_ANNOTATIONS: dict[str, Any] = {
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "User": User,
    "GuildMember": GuildMember,
    "Member": GuildMember,
    "Guild": Guild,
    "Channel": Channel,
    "Role": Role,
    "Message": Message,
    "Invite": Invite,
    "Colour": Colour,
    "Color": Color,
    "Emoji": Emoji,
    "PartialEmoji": PartialEmoji,
}


async def run_converter(
    ctx: Any,
    converter: Any,
    argument: str,
    param: inspect.Parameter | None = None,
) -> Any:
    """Convert one argument according to a parameter annotation.

    Handles, in order: string annotations of common type names, no annotation or
    `str` (text unchanged), `Union` and `Optional` (each type tried in turn;
    `Optional` gives `None` on failure), `Literal`, `bool`, `int` and `float`,
    `Converter` instances and subclasses, the model types `User`, `GuildMember`,
    `Guild`, `Channel`, `Role`, `Message`, `Invite`, `Colour`, `Emoji` and
    `PartialEmoji`, and finally any other callable, called with the text.

    Args:
        ctx: The invocation context.
        converter: The parameter annotation.
        argument: The argument text.
        param: The parameter being converted, reported by `BadUnionArgument`.

    Returns:
        The converted value.

    Raises:
        BadArgument: The argument could not be converted, or a subclass of it from
            the converter used.
        BadUnionArgument: No type in a `Union` could convert the argument.
    """
    if isinstance(converter, str):
        converter = _NAMED_ANNOTATIONS.get(converter, str)
    if converter is inspect.Parameter.empty or converter is str:
        return argument
    origin = get_origin(converter)
    args = get_args(converter)
    if origin in {Union, types.UnionType}:
        if type(None) in args:
            inner = [arg for arg in args if arg is not type(None)][0]
            try:
                return await run_converter(ctx, inner, argument, param)
            except BadArgument:
                return None
        errors: list[Exception] = []
        for inner in args:
            try:
                return await run_converter(ctx, inner, argument, param)
            except BadArgument as exc:
                errors.append(exc)
        raise BadUnionArgument(param, args, errors)
    if origin is Literal:
        literal_args = args
        converted = argument
        for literal in literal_args:
            try:
                converted = await run_converter(ctx, type(literal), argument, param)
            except BadArgument:
                continue
            if converted == literal:
                return converted
        raise BadArgument(f"{argument!r} does not match any literal choice")
    if origin is not None and type(None) in args:
        inner = [arg for arg in args if arg is not type(None)][0]
        try:
            return await run_converter(ctx, inner, argument, param)
        except BadArgument:
            return None
    if converter is bool:
        lowered = argument.lower()
        if lowered in {"yes", "y", "true", "t", "1", "on", "enable"}:
            return True
        if lowered in {"no", "n", "false", "f", "0", "off", "disable"}:
            return False
        raise BadBoolArgument(argument)
    if converter in {int, float}:
        try:
            return converter(argument)
        except ValueError as exc:
            kind = "a whole number" if converter is int else "a number"
            raise BadArgument(f"Expected {kind}, got {argument!r}") from exc
    if isinstance(converter, Converter):
        return await converter.convert(ctx, argument)
    if isinstance(converter, type) and issubclass(converter, Converter):
        return await converter().convert(ctx, argument)
    model_converter = (
        _MODEL_CONVERTERS.get(converter) if isinstance(converter, type) else None
    )
    if model_converter is not None:
        return await model_converter().convert(ctx, argument)
    try:
        return converter(argument)
    except Exception as exc:
        raise BadArgument(str(exc)) from exc


__all__ = (
    "Converter",
    "IDConverter",
    "UserConverter",
    "MemberConverter",
    "GuildConverter",
    "TextChannelConverter",
    "ThreadConverter",
    "RoleConverter",
    "MessageConverter",
    "ColourConverter",
    "EmojiConverter",
    "PartialEmojiConverter",
    "GameConverter",
    "InviteConverter",
    "clean_content",
    "Greedy",
    "Range",
    "run_converter",
)
