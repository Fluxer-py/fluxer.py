"""The `Context` object passed to every command callback."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..._model_factory import _snapshot
from ...errors import NotFound
from ...models.member import GuildMember

if TYPE_CHECKING:
    from .view import StringView
    from .bot import Bot
    from .core import Command
    from ...models import Channel, Guild, Message, User


class Context:
    """Everything about one command invocation: the message, command and arguments.

    The bot creates one for each message with `Bot.get_context()` and passes it as
    the `ctx` argument of command callbacks, checks, hooks and error handlers.

    Attributes:
        bot: The bot that received the message.
        message: The message that triggered the command.
        prefix: The prefix the message started with, or `None` if it matched no
            prefix.
        command: The command being invoked, or `None` if no command matched.
        invoked_with: The command name or alias as the user typed it, or `None` if
            no prefix matched.
        view: The `StringView` used to read arguments from the message content.
        args: The positional arguments the callback was called with, filled in
            after argument parsing.
        kwargs: The keyword arguments the callback was called with, filled in after
            argument parsing.
        command_failed: Whether the command raised an error, including errors its
            own error handler dealt with.
        invoked_subcommand: The subcommand that will run after (or instead of) the
            group, or `None`. Set when a group is invoked.
        subcommand_passed: The word typed after a group name, whether or not it
            matched a subcommand, or `None` if nothing followed.
        invoked_parents: The group names typed before the command, outermost
            first, such as `["tag"]` for `!tag create`.
    """

    bot: Bot
    message: Message
    prefix: str | None
    command: Command | None
    invoked_with: str | None

    def __init__(self, **attrs: Any) -> None:
        """Create a context. You normally get one from `Bot.get_context()` instead.

        Args:
            **attrs: The fields to set: `bot` and `message` (required), and `prefix`,
                `command`, `invoked_with` and `view` (optional).
        """
        self.bot = attrs["bot"]
        self.message = attrs["message"]
        self.prefix = attrs.get("prefix")
        self.command = attrs.get("command")
        self.invoked_with = attrs.get("invoked_with")
        self.view: StringView | None = attrs.get("view")
        self.args: list[Any] = []
        self.kwargs: dict[str, Any] = {}
        self.command_failed: bool = False
        self.invoked_subcommand: Command | None = None
        self.subcommand_passed: str | None = None
        self.invoked_parents: list[str] = []
        # Where the arguments of the command now running start in `view`.
        self._arguments_start: int | None = None

    def _mark_arguments_start(self) -> None:
        if self.view is not None:
            self._arguments_start = self.view.index

    @property
    def cog(self) -> Any | None:
        """The cog the invoked command belongs to, or `None`."""
        return getattr(self.command, "cog", None)

    @property
    def valid(self) -> bool:
        """Whether a command was found for this message."""
        return self.command is not None

    @property
    def guild(self) -> Guild | None:
        """The guild the message was sent in.

        `None` in direct messages or when the guild isn't cached.
        """
        return self.message.guild

    @property
    def channel(self) -> Channel | None:
        """The channel the message was sent in, or `None` when it isn't cached."""
        return self.message.channel

    @property
    def author(self) -> User | GuildMember:
        """The user who sent the message.

        This is `message.author`: a `GuildMember` when the message payload included the
        membership or the member is cached, otherwise a `User`. Use `fetch_author()` to
        get the `GuildMember` regardless of the cache.
        """
        return self.message.author

    async def fetch_author(self) -> User | GuildMember:
        """Return the author as a `GuildMember`, fetching it if it isn't cached.

        The fetched member is an independent snapshot; it is not added to the member
        cache and does not replace `ctx.author`.

        Returns:
            The author's `GuildMember` in a guild. The `User` in direct messages, for
            webhook messages, or when the author is no longer a member of the guild.

        Raises:
            HTTPException: Fetching the member failed for a reason other than the
                member not existing.
        """
        message = self.message
        author = message.author
        if isinstance(author, GuildMember) or message.webhook_id is not None:
            return author
        guild_id = message.guild_id
        if guild_id is None:
            channel = message.channel
            guild_id = channel.guild_id if channel is not None else None
        if guild_id is None:
            return author
        cached = self.bot.get_member(guild_id, author.id)
        if cached is not None:
            return cached
        http = self.bot._http
        if http is None:
            return author
        try:
            data = await http.get_guild_member(guild_id, author.id)
        except NotFound:
            return author
        member = _snapshot(GuildMember.from_data, data, http, guild_id=guild_id)
        if "user" not in data:
            member.user = author
        return member

    async def send(self, content: str | None = None, **kwargs: Any) -> Message:
        """Send a message to the channel the command was used in.

        Args:
            content: The text of the message.
            **kwargs: Other message options, as accepted by `Message.send()` (for
                example `embed`, `files` or `allowed_mentions`).

        Returns:
            The message that was sent.

        Raises:
            Forbidden: The bot can't send messages in the channel.
            HTTPException: Sending the message failed.
        """
        return await self.message.send(content, **kwargs)

    async def reply(self, content: str | None = None, **kwargs: Any) -> Message:
        """Reply to the message that invoked the command.

        Args:
            content: The text of the reply.
            **kwargs: Other message options, as accepted by `Message.reply()`.

        Returns:
            The message that was sent.

        Raises:
            Forbidden: The bot can't send messages in the channel.
            HTTPException: Sending the message failed.
        """
        return await self.message.reply(content, **kwargs)

    async def invoke(self, command: Command, /, *args: Any, **kwargs: Any) -> Any:
        """Call another command's callback directly with this context.

        Checks, cooldowns, argument conversion and hooks are all skipped. The
        callback receives the command's cog (if it has one), this context, then
        `args` and `kwargs`, already converted. This context isn't changed, so
        `ctx.command` is still the command that is running.

        ```python
        @bot.command()
        async def hi(ctx, name: str):
            await ctx.send(f"Hi {name}!")

        @bot.command()
        async def welcome(ctx):
            await ctx.invoke(hi, ctx.author.display_name)
        ```

        Args:
            command: The command to call.
            *args: Positional arguments passed to the callback after the context.
            **kwargs: Keyword arguments passed to the callback.

        Returns:
            Whatever the callback returns.
        """
        return await command(self, *args, **kwargs)

    async def reinvoke(self, *, call_hooks: bool = False, restart: bool = True) -> Any:
        """Run the command again, skipping checks, cooldowns and error handlers.

        The arguments are parsed again from the message, and the callback runs with
        the new values. The enabled flag, checks, cooldowns and concurrency limits are
        not applied, and an error is raised to the caller instead of going to the
        error handlers. A callback's exception is raised as it is, not wrapped in
        `CommandInvokeError`.

        This is mostly useful in an error handler, for example to let the bot's
        owner skip a cooldown:

        ```python
        @bot.event
        async def on_command_error(ctx, error):
            owner = await bot.is_owner(ctx.author)
            if isinstance(error, commands.CommandOnCooldown) and owner:
                await ctx.reinvoke()
            else:
                ...
        ```

        A `UserInputError` comes back the same way, since the arguments are the
        ones the user typed. Use `invoke()` to retry with other values.

        Afterwards `view`, `invoked_with`, `invoked_subcommand`, `subcommand_passed`,
        `invoked_parents` and `command` are put back as they were; `args`, `kwargs`
        and `command_failed` keep the values from the new run.

        Args:
            call_hooks: Whether to run the before-invoke and after-invoke hooks of
                each command that runs, its cog and the bot.
            restart: `True` to start again from the top-level command, running
                parent groups again as an invocation would. `False` to run only
                `command`, with its arguments read again from the start.

        Returns:
            Whatever the command returns.

        Raises:
            ValueError: The context has no command or no parser view.
            UserInputError: An argument is missing or couldn't be converted.
            Exception: Whatever a callback or a hook raises.
        """
        command = self.command
        view = self.view
        if command is None or view is None:
            raise ValueError("This context is not valid.")

        saved_view = (view.index, view.previous)
        saved = (
            self.invoked_with,
            self.invoked_subcommand,
            self.subcommand_passed,
            self.invoked_parents,
            self._arguments_start,
        )
        if restart:
            target = command.root_parent or command
            view.index = len(self.prefix or "")
            view.previous = view.index
            view.skip_ws()
            self.invoked_parents = []
            self.invoked_with = view.get_word()
        else:
            target = command
            if self._arguments_start is not None:
                view.index = view.previous = self._arguments_start
            self.invoked_parents = list(self.invoked_parents)
        try:
            return await target.reinvoke(self, call_hooks=call_hooks)
        finally:
            self.command = command
            view.index, view.previous = saved_view
            (
                self.invoked_with,
                self.invoked_subcommand,
                self.subcommand_passed,
                self.invoked_parents,
                self._arguments_start,
            ) = saved

    async def send_help(self, *args: Any) -> Any:
        """Show the bot's help command, as if the user had typed it.

        With no arguments this shows the help for the whole bot. Otherwise the
        arguments are turned into strings and joined with spaces to name a cog, command
        or subcommand.

        Args:
            *args: The cog or command to show help for, for example
                `ctx.send_help("tag", "create")`.

        Returns:
            Whatever the help command returns, or `None` if the bot has no help
            command.
        """
        if self.bot.help_command is None:
            return None
        return await self.bot.help_command.command_callback(
            self, command=" ".join(map(str, args)) or None
        )


__all__ = ("Context",)
