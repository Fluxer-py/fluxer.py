"""`Bot` and `AutoShardedBot`, which run prefix commands, and the prefix helpers."""

from __future__ import annotations

import asyncio

import importlib
import inspect
import logging
import sys
from collections.abc import Awaitable, Callable, Iterable
from typing import Any, TypeGuard, cast

from ...client import Client
from ...shard import AutoShardedClient
from ...enums import Intents
from ..._types import UNSET
from ...models import Message
from .context import Context
from .core import Command, GroupMixin, _maybe_await
from .errors import (
    CheckFailure,
    CommandError,
    CommandNotFound,
    ExtensionAlreadyLoaded,
    ExtensionFailed,
    ExtensionNotFound,
    ExtensionNotLoaded,
    NoEntryPointError,
)
from .help import DefaultHelpCommand, HelpCommand
from .view import StringView

log = logging.getLogger(__name__)

Prefix = (
    str
    | Iterable[str]
    | Callable[["Bot", Message], str | Iterable[str] | Awaitable[str | Iterable[str]]]
)
_default_help_command = object()


def _is_default_help_command(value: HelpCommand | None | object) -> TypeGuard[object]:
    return value is _default_help_command


def _cog_overrides(cog: Any, name: str) -> bool:
    """Whether `cog` replaces the base `Cog` method `name` (False for non-`Cog`s)."""
    overrides = getattr(cog, "_overrides_hook", None)
    return bool(overrides and overrides(name))


def when_mentioned(bot: "Bot", message: Message, /) -> list[str]:
    """Use a mention of the bot as the command prefix.

    Pass it as `command_prefix=commands.when_mentioned`.

    Args:
        bot: The bot resolving the prefix.
        message: The message being checked.

    Returns:
        Both mention forms of the bot user, each followed by a space, or an empty
        list before the bot has logged in.
    """
    if bot.user is None:
        return []
    return [f"<@{bot.user.id}> ", f"<@!{bot.user.id}> "]


def when_mentioned_or(*prefixes: str) -> Callable[["Bot", Message], list[str]]:
    """Use a mention of the bot or any of `prefixes` as the command prefix.

    Pass it as `command_prefix=commands.when_mentioned_or("!", "?")`. Inside a
    custom prefix function, call the result yourself:
    `commands.when_mentioned_or(prefix)(bot, message)`.

    Args:
        *prefixes: Extra prefixes accepted besides the mention.

    Returns:
        A prefix function taking `(bot, message)`.
    """

    def inner(bot: "Bot", message: Message) -> list[str]:
        return when_mentioned(bot, message) + list(prefixes)

    return inner


class Bot(GroupMixin, Client):
    """A [Client][fluxer.Client] that also runs prefix commands.

    Every received message is checked for a command automatically; you don't need
    to call `process_commands()` from an `on_message` listener. Commands, cogs and
    extensions are registered on the bot, and errors are reported to
    `on_command_error`.

    Attributes:
        command_prefix: A string, a list of strings, or a function taking
            `(bot, message)` that returns either; the function may be async.
        description: Text shown at the top of the default help output.
        owner_id: The user ID treated as the bot's owner by `is_owner()`, or `None`.
        owner_ids: User IDs treated as owners when `owner_id` is not set.
    """

    description: str
    owner_id: int | None
    owner_ids: set[int]

    def __init__(
        self,
        command_prefix: Prefix,
        *,
        help_command: HelpCommand | None | object = _default_help_command,
        description: str | None = None,
        intents: Intents | None = None,
        api_url: str | None = None,
        instance_url: str | None = None,
        max_retries: int = 4,
        retry_forever: bool = False,
        **options: Any,
    ) -> None:
        """Create the bot.

        Args:
            command_prefix: A string, a list of strings, or a function taking
                `(bot, message)` that returns either; the function may be async. See
                `get_prefix()`.
            help_command: The help command to use. Defaults to a
                `DefaultHelpCommand`; pass `None` to have no help command.
            description: Text shown at the top of the default help output.
            intents: Accepted for compatibility. Fluxer does not filter Gateway events
                by intents.
            api_url: A versioned REST base URL to use instead of the default, including
                any instance path prefix.
            instance_url: The origin of a Fluxer instance whose discovery document
                gives the API URL.
            max_retries: How many times a failed request is retried; 0 disables
                retries.
            retry_forever: Whether retryable failures are retried without a limit.
            **options: Further settings. The bot reads `case_insensitive`, `owner_id`
                and `owner_ids`, and passes `max_messages`, `cache_members`,
                `max_private_channels`, `enable_debug_events`, `allowed_mentions`,
                `shard_id`, `shard_count` and `ignored_events` on to
                [Client][fluxer.Client]. Other keys are ignored.
        """
        Client.__init__(
            self,
            intents=intents,
            api_url=api_url,
            instance_url=instance_url,
            max_retries=max_retries,
            retry_forever=retry_forever,
            max_messages=int(options.get("max_messages", 1000)),
            cache_members=bool(options.get("cache_members", True)),
            enable_debug_events=bool(options.get("enable_debug_events", False)),
            allowed_mentions=options.get("allowed_mentions"),
            shard_id=options.get("shard_id"),
            shard_count=options.get("shard_count"),
            ignored_events=options.get("ignored_events"),
            max_private_channels=options.get("max_private_channels", UNSET),
        )
        GroupMixin.__init__(self)
        self.command_prefix: Prefix = command_prefix
        self.description = description or ""
        self._case_insensitive = bool(options.get("case_insensitive", False))
        self.owner_id = options.get("owner_id")
        self.owner_ids = set(options.get("owner_ids", ()))
        self._checks: list[Callable[[Context], Any]] = []
        self._check_once: list[Callable[[Context], Any]] = []
        self._cogs: dict[str, Any] = {}
        self._extensions: dict[str, Any] = {}
        self._before_invoke: Callable[[Context], Awaitable[Any]] | None = None
        self._after_invoke: Callable[[Context], Awaitable[Any]] | None = None
        self._help_command: HelpCommand | None = None
        if _is_default_help_command(help_command):
            help_command = DefaultHelpCommand()
        self.help_command = cast(HelpCommand | None, help_command)

    @property
    def commands(self) -> list[Command]:
        """The unique top-level commands registered on the bot."""
        return GroupMixin.commands.fget(self)  # type: ignore[attr-defined]

    @property
    def cogs(self) -> dict[str, Any]:
        """A copy of the loaded cogs, keyed by their `qualified_name`."""
        return self._cogs.copy()

    @property
    def extensions(self) -> dict[str, Any]:
        """The loaded extension modules, keyed by module name. A copy."""
        return self._extensions.copy()

    @property
    def help_command(self) -> HelpCommand | None:
        """The help command, or `None` when help is disabled.

        Setting it removes the old help command and registers the new one.
        """
        return self._help_command

    @help_command.setter
    def help_command(self, value: HelpCommand | None) -> None:
        """Replace the help command.

        Args:
            value: The new help command, or `None` to remove help.

        Raises:
            TypeError: `value` is neither a `HelpCommand` nor `None`.
        """
        if value is not None and not isinstance(value, HelpCommand):
            raise TypeError("help_command must be a HelpCommand or None")
        if self._help_command is not None:
            self._help_command._remove_from_bot(self)
        self._help_command = value
        if value is not None:
            value._add_to_bot(self)

    def check(self, func: Callable[[Context], Any]) -> Callable[[Context], Any]:
        """A decorator that adds a global check, run before every command.

        Args:
            func: A callable taking the `Context` and returning a bool or an awaitable
                bool.

        Returns:
            `func`, unchanged.
        """
        self.add_check(func)
        return func

    def add_check(
        self, func: Callable[[Context], Any], *, call_once: bool = False
    ) -> None:
        """Add a global check.

        Regular global checks run with each command's own checks, so they also apply to
        subcommands and when the help command filters commands. `call_once` checks run
        once per message, before the command is prepared. A false result raises
        `CheckFailure`.

        Args:
            func: A callable taking the `Context` and returning a bool or an awaitable
                bool.
            call_once: Whether to add it as a once-per-invocation check.
        """
        (self._check_once if call_once else self._checks).append(func)

    def remove_check(
        self, func: Callable[[Context], Any], *, call_once: bool = False
    ) -> None:
        """Remove a global check. Does nothing if it isn't registered.

        Args:
            func: The check to remove.
            call_once: Whether it was added as a once-per-invocation check.
        """
        target = self._check_once if call_once else self._checks
        if func in target:
            target.remove(func)

    def check_once(self, func: Callable[[Context], Any]) -> Callable[[Context], Any]:
        """A decorator that adds a global check run once per invocation.

        Args:
            func: A callable taking the `Context` and returning a bool or an awaitable
                bool.

        Returns:
            `func`, unchanged.
        """
        self.add_check(func, call_once=True)
        return func

    async def can_run(self, ctx: Context, *, call_once: bool = False) -> bool:
        """Run the global checks for a context.

        Args:
            ctx: The invocation context.
            call_once: Whether to run the once-per-invocation checks instead of the
                regular ones.

        Returns:
            `True` if every check passed. The checks run in the order they were added
            and stop at the first one that fails.
        """
        for check in list(self._check_once if call_once else self._checks):
            if not await _maybe_await(check(ctx)):
                return False
        return True

    async def is_owner(self, user: Any) -> bool:
        """Check whether a user is an owner of the bot.

        If `owner_id` is set, only that user is an owner. Otherwise, if `owner_ids` is
        set, those users are. With neither set, only the bot's own account counts;
        the application owner is not looked up.

        Args:
            user: The user or member to check.

        Returns:
            `True` if the user is an owner.
        """
        user_id = getattr(user, "id", None)
        if self.owner_id is not None:
            return user_id == self.owner_id
        if self.owner_ids:
            return user_id in self.owner_ids
        return self.user is not None and user_id == self.user.id

    def before_invoke(
        self, coro: Callable[[Context], Awaitable[Any]]
    ) -> Callable[[Context], Awaitable[Any]]:
        """Register a coroutine to run before every command.

        It runs after checks, cooldowns and argument parsing, and before the command's
        own `before_invoke` hook. It receives the `Context`.

        Args:
            coro: The coroutine function to register.

        Returns:
            `coro`, unchanged.
        """
        self._before_invoke = coro
        return coro

    def after_invoke(
        self, coro: Callable[[Context], Awaitable[Any]]
    ) -> Callable[[Context], Awaitable[Any]]:
        """Register a coroutine to run after every command that completes.

        It runs after the command's own `after_invoke` hook and receives the `Context`.
        It does not run when the command raises.

        Args:
            coro: The coroutine function to register.

        Returns:
            `coro`, unchanged.
        """
        self._after_invoke = coro
        return coro

    async def get_prefix(self, message: Message) -> str | Iterable[str]:
        """Resolve the command prefixes for a message.

        Uses `command_prefix`: a string or list of strings is returned as is, and a
        function is called with `(bot, message)` and awaited if it returns an awaitable.
        Override this in a subclass for custom prefix logic, such as per-guild prefixes.

        Args:
            message: The message being checked.

        Returns:
            One prefix or several prefixes the message may start with.
        """
        prefix = self.command_prefix
        if callable(prefix):
            value = prefix(self, message)
            return await value if inspect.isawaitable(value) else value
        return prefix

    async def get_context(
        self, message: Any, *, cls: type[Context] = Context
    ) -> Context:
        """Build the invocation context for a message.

        Finds the longest prefix the message starts with, then looks up the first word
        after it among the top-level commands.

        Args:
            message: The message to parse.
            cls: The `Context` subclass to create.

        Returns:
            The context. Its `prefix` is `None` if no prefix matched, and its `command`
            is `None` if no command matched; check `ctx.valid`.
        """
        prefixes = await self.get_prefix(cast(Message, message))
        view = StringView(message.content or "")
        normalized_prefixes = (
            [prefixes] if isinstance(prefixes, str) else list(prefixes)
        )
        prefix = view.find_prefix(normalized_prefixes)
        ctx = cls(bot=self, message=message, prefix=prefix, view=view)
        if prefix is None:
            return ctx
        view.index = len(prefix)
        view.skip_ws()
        invoked = view.get_word()
        lookup = self._command_key(invoked)
        command = self.all_commands.get(lookup)
        ctx.invoked_with = invoked
        ctx.command = command
        return ctx

    async def invoke(self, ctx: Context) -> None:
        """Run the command in a context and report any error.

        Fires `on_command`, runs the once-per-invocation global checks, then invokes the
        command. Command errors go to the command's error handlers and
        `on_command_error`. `on_command_completion` fires when the command succeeds.
        If a prefix matched but no command did, `CommandNotFound` is reported.

        Args:
            ctx: The context from `get_context()`.
        """
        if ctx.command is None:
            if ctx.invoked_with:
                await self._dispatch_command_error(
                    ctx, CommandNotFound(ctx.invoked_with)
                )
            return
        self.dispatch("on_command", ctx)
        try:
            if not await self.can_run(ctx, call_once=True):
                raise CheckFailure("The global check once functions failed.")
            await ctx.command.invoke(ctx)
        except CommandError as exc:
            if ctx.command is not None:
                await ctx.command.dispatch_error(ctx, exc)
            else:
                await self._dispatch_command_error(ctx, exc)
        else:
            if not ctx.command_failed:
                self.dispatch("on_command_completion", ctx)

    async def _dispatch_command_error(self, ctx: Context, exc: CommandError) -> None:
        ctx.command_failed = True
        self.dispatch("on_command_error", ctx, exc)
        await self.on_command_error(ctx, exc)

    async def process_commands(self, message: Message) -> None:
        """Find and run the command in a message.

        Messages from bots are ignored. The bot already calls this for every message it
        receives, so call it yourself only for messages that didn't come through the
        Gateway; calling it from an `on_message` listener runs commands twice.

        Args:
            message: The message to process.
        """
        if getattr(message.author, "bot", False):
            return
        ctx = await self.get_context(message)
        await self.invoke(ctx)

    async def on_command_error(self, context: Context, exception: Exception) -> None:
        """Default handler for command errors, run after any local handlers.

        It logs the error unless something else handles it: a listener registered as
        `on_command_error` (`@bot.event`, `bot.listen()` or `Cog.listener()`), the
        command's `@command.error` handler, or the cog's `cog_command_error`. Listeners
        receive every error, including ones a local handler already saw. Override this
        method in a subclass to replace the default logging.

        Args:
            context: The context of the failed command.
            exception: The command error.
        """
        if self._event_handlers.get("on_command_error"):
            return
        command = context.command
        if command is not None and command.has_error_handler():
            return
        cog = context.cog
        if cog is not None and getattr(cog, "has_error_handler", None):
            if cog.has_error_handler():
                return
        log.exception(
            "Ignoring exception in command %s", context.command, exc_info=exception
        )

    def _on_gateway_message(self, message: Message) -> None:
        """Run commands independently of ordered Gateway cache updates."""
        task = asyncio.create_task(
            self._run_event_handler("command", self.process_commands, message)
        )
        self._handler_tasks.add(task)
        task.add_done_callback(self._handler_tasks.discard)

    async def add_cog(self, cog: Any) -> None:
        """Add a cog, registering its commands and listeners.

        Each command is copied and bound to the cog, with the cog's `command_attrs`
        applied, and all names are checked. Then `cog_load()` is awaited, and only
        after it returns are the commands, listeners and any `bot_check()` or
        `bot_check_once()` the cog overrides registered. If a name clashes or
        `cog_load()` raises, nothing of the cog is added. If a clash appears while
        `cog_load()` runs, `cog_unload()` is awaited before the error is raised.

        Args:
            cog: The cog instance to add.

        Raises:
            ValueError: A cog with the same name is already loaded.
            CommandRegistrationError: A command name or alias clashes with one already
                registered.
            Exception: Whatever `cog_load()` raises.
        """
        name = (
            cog.qualified_name
            if hasattr(cog, "qualified_name")
            else cog.__class__.__name__
        )
        if name in self._cogs:
            raise ValueError(f"Cog {name!r} is already loaded")
        bound_commands: list[Command] = []
        settings = getattr(type(cog), "__cog_settings__", {})
        for command in cog.get_commands():
            bound = command.copy()
            bound.cog = cog
            bound._apply_cog_settings(settings)
            for child in (
                bound.walk_commands() if hasattr(bound, "walk_commands") else [bound]
            ):
                child.cog = cog
                child._apply_cog_settings(settings)
            bound_commands.append(bound)
        self._check_cog_commands(bound_commands)
        await cog.cog_load()
        # cog_load() may have awaited while other code registered commands or cogs.
        try:
            if name in self._cogs:
                raise ValueError(f"Cog {name!r} is already loaded")
            self._check_cog_commands(bound_commands)
        except Exception:
            await cog.cog_unload()
            raise
        for bound in bound_commands:
            self.add_command(bound)
        self._cogs[name] = cog
        if _cog_overrides(cog, "bot_check"):
            self.add_check(cog.bot_check)
        if _cog_overrides(cog, "bot_check_once"):
            self.add_check(cog.bot_check_once, call_once=True)
        for listener_name, listener in cog.get_listeners():
            self.add_listener(listener, listener_name)

    def _check_cog_commands(self, commands: list[Command]) -> None:
        """Raise `CommandRegistrationError` if any of `commands` can't be added."""
        pending = self.all_commands.copy()
        for command in commands:
            self._check_command(command, pending)
            for invocation in (command.name, *command.aliases):
                pending[self._command_key(invocation)] = command

    def get_cog(self, name: str) -> Any | None:
        """Return a loaded cog by name.

        Args:
            name: The cog's `qualified_name`, which is its class name by default.

        Returns:
            The cog, or `None` if no cog has that name.
        """
        return self._cogs.get(name)

    async def remove_cog(self, name: str) -> Any | None:
        """Remove a cog along with its commands and listeners.

        The cog's commands, global checks and listeners are removed first, then
        `cog_unload()` is awaited. The cog stays removed even if `cog_unload()`
        raises.

        Args:
            name: The cog's `qualified_name`.

        Returns:
            The removed cog, or `None` if no cog has that name.

        Raises:
            Exception: Whatever `cog_unload()` raises.
        """
        cog = self._cogs.pop(name, None)
        if cog is None:
            return None
        if self.help_command is not None and self.help_command.cog is cog:
            self.help_command.cog = None
        try:
            for command in cog.get_commands():
                self.remove_command(command.name)
            if _cog_overrides(cog, "bot_check"):
                self.remove_check(cog.bot_check)
            if _cog_overrides(cog, "bot_check_once"):
                self.remove_check(cog.bot_check_once, call_once=True)
            for listener_name, listener in cog.get_listeners():
                self.remove_listener(listener, listener_name)
        finally:
            await cog.cog_unload()
        return cog

    async def load_extension(self, name: str, *, package: str | None = None) -> None:
        """Import an extension module and call its `setup` function.

        `setup` receives the bot and may be a coroutine function. If it raises, anything
        it registered is removed and the module is dropped from `sys.modules`.

        Args:
            name: The module to import, in dotted form such as `"cogs.admin"`.
            package: The package to resolve a relative `name` against.

        Raises:
            ExtensionAlreadyLoaded: The extension is already loaded.
            ExtensionNotFound: Importing the module raised `ModuleNotFoundError`.
            NoEntryPointError: The module has no `setup` function.
            ExtensionFailed: `setup` raised an exception.
        """
        if name in self._extensions:
            raise ExtensionAlreadyLoaded(name=name)
        try:
            module = importlib.import_module(name, package)
        except ModuleNotFoundError as exc:
            raise ExtensionNotFound(str(exc), name=name) from exc
        setup = getattr(module, "setup", None)
        if setup is None:
            raise NoEntryPointError(name=name)
        try:
            result = setup(self)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            # Roll back anything setup registered before failing.
            await self._remove_module_references(name)
            self._purge_modules(name)
            raise ExtensionFailed(name, exc) from exc
        self._extensions[name] = module

    async def unload_extension(self, name: str) -> None:
        """Unload an extension along with the cogs, commands and listeners it added.

        The module's optional `teardown` function is called with the bot (and awaited if
        needed) after its cogs, commands and listeners are removed. The module and its
        submodules are dropped from `sys.modules`.

        Args:
            name: The module name the extension was loaded with.

        Raises:
            ExtensionNotLoaded: The extension isn't loaded.
        """
        if name not in self._extensions:
            raise ExtensionNotLoaded(name=name)
        module = self._extensions.pop(name)
        try:
            await self._remove_module_references(name)
            teardown = getattr(module, "teardown", None)
            if teardown:
                result = teardown(self)
                if inspect.isawaitable(result):
                    await result
        finally:
            self._purge_modules(name)

    @staticmethod
    def _is_submodule(parent: str, child: str | None) -> bool:
        """Return whether `child` is `parent` or a module nested under it."""
        return child is not None and (child == parent or child.startswith(f"{parent}."))

    async def _remove_module_references(self, name: str) -> None:
        """Remove cogs, commands, and listeners defined in an extension module."""
        for cog_name, cog in list(self._cogs.items()):
            if self._is_submodule(name, type(cog).__module__):
                await self.remove_cog(cog_name)
        for command in self.commands:
            module = getattr(command.callback, "__module__", None)
            if self._is_submodule(name, module):
                self.remove_command(command.name)
        for handlers in self._event_handlers.values():
            handlers[:] = [
                handler
                for handler in handlers
                if not self._is_submodule(name, getattr(handler, "__module__", None))
            ]

    @staticmethod
    def _purge_modules(name: str) -> None:
        """Drop an extension and its submodules from the import cache."""
        for module_name in list(sys.modules):
            if Bot._is_submodule(name, module_name):
                del sys.modules[module_name]

    async def reload_extension(self, name: str, *, package: str | None = None) -> None:
        """Unload an extension and load it again.

        If loading fails, the extension stays unloaded.

        Args:
            name: The module name the extension was loaded with.
            package: The package to resolve a relative `name` against.

        Raises:
            ExtensionNotLoaded: The extension isn't loaded.
            ExtensionNotFound: Importing the module again failed.
            NoEntryPointError: The module no longer has a `setup` function.
            ExtensionFailed: `setup` raised an exception.
        """
        await self.unload_extension(name)
        await self.load_extension(name, package=package)


class AutoShardedBot(Bot, AutoShardedClient):
    """A `Bot` that runs several Gateway shards, like `AutoShardedClient`.

    It takes the `Bot` arguments plus `shard_ids`, `shard_count` and
    `shard_connect_timeout`.

    Attributes:
        shard_ids: The shard IDs this bot runs, or `None` for all of them.
        shard_count: The total number of shards, or `None` until the bot starts and
            asks the API.
        shard_connect_timeout: The most seconds to wait for a shard's READY before
            starting the next one, or `None` to wait indefinitely.
    """

    def __init__(
        self,
        command_prefix: Prefix,
        *,
        shard_ids: list[int] | tuple[int, ...] | None = None,
        shard_count: int | None = None,
        shard_connect_timeout: float | None = 180.0,
        **options: Any,
    ) -> None:
        """Create the bot.

        Args:
            command_prefix: The command prefix, as for `Bot`.
            shard_ids: The shards to run in this process; defaults to all of them.
            shard_count: The total number of shards; asked from the API when omitted.
            shard_connect_timeout: The most seconds to wait for each shard's READY
                before starting the next one.
            **options: Options accepted by `Bot`, except `shard_id`, which is ignored.
        """
        options.pop("shard_id", None)
        Bot.__init__(self, command_prefix, **options)
        self._init_sharding(
            shard_ids=shard_ids,
            shard_count=shard_count,
            shard_connect_timeout=shard_connect_timeout,
        )


__all__ = ("when_mentioned", "when_mentioned_or", "Bot", "AutoShardedBot")
