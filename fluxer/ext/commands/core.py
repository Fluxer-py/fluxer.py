"""Commands, command groups, and the decorators for checks, cooldowns and hooks."""

from __future__ import annotations

import asyncio
import inspect
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any, get_type_hints

from ...enums import Permissions
from ...permissions import _effective_permissions
from .context import Context
from .converter import _Greedy, run_converter
from .cooldowns import BucketType, CooldownMapping, MaxConcurrency
from .errors import (
    CheckFailure,
    CommandError,
    CommandInvokeError,
    CommandOnCooldown,
    CommandRegistrationError,
    DisabledCommand,
    MissingPermissions,
    MissingRequiredArgument,
)
from .view import StringView

Check = Callable[[Context], bool | Awaitable[bool]]


async def _maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


def _takes_self(func: Callable[..., Any]) -> bool:
    """Whether the callback's first parameter is a cog's `self`.

    True for a plain function written in a class body (its qualified name has a
    class part right before the function name) and for a function whose first
    parameter is named `self`. A bound method already has `self` filled in.
    """
    if inspect.ismethod(func):
        return False
    parts = getattr(func, "__qualname__", "").split(".")
    if len(parts) >= 2 and parts[-2] != "<locals>":
        return True
    first = next(iter(inspect.signature(func).parameters.values()), None)
    return first is not None and first.name == "self"


async def _report_errors(ctx: Context, step: Callable[[], Awaitable[Any]]) -> Any:
    """Await `step`, marking the context failed and wrapping non-command errors."""
    try:
        return await step()
    except CommandError:
        ctx.command_failed = True
        raise
    except Exception as exc:
        ctx.command_failed = True
        raise CommandInvokeError(exc) from exc


class Command:
    """A prefix command: a coroutine callback plus its name, checks and settings.

    Create commands with the `command()` decorator (or `Bot.command()` /
    `Group.command()`) rather than directly.

    When the command runs, the callback receives the cog instance first if the
    command belongs to a cog, then the `Context` (whatever its parameter is called),
    then one converted value per remaining parameter. A keyword-only parameter
    (after `*`) receives the rest of the message, and `*args` receives all
    remaining arguments.

    Attributes:
        name: The name the command is invoked with. Defaults to the callback's
            function name.
        aliases: Other names the command can be invoked with.
        help: The long help text. Defaults to the callback's docstring, or an empty
            string.
        brief: A short description for the help listing, or `None` to use the first
            line of `help`.
        description: Text shown above the signature in the help for this command.
        enabled: Whether the command can be invoked. When `False`, invoking it
            raises `DisabledCommand`.
        hidden: Whether the help command leaves this command out of listings.
        callback: The coroutine function that runs the command.
        checks: The checks that must all pass before the command runs. Each takes
            the `Context` and returns a bool (or an awaitable bool).
        cog: The cog the command belongs to, or `None`.
        parent: The group this command is a subcommand of, or `None`.
        on_error: The local error handler registered with `error()`. The attribute
            only exists once a handler is registered, so
            `hasattr(command, "on_error")` tells you whether there is one.
        before_invoke_hook: The coroutine registered with `before_invoke()`, or
            `None`.
        after_invoke_hook: The coroutine registered with `after_invoke()`, or `None`.
    """

    name: str
    aliases: list[str]
    help: str
    brief: str | None
    description: str
    enabled: bool
    hidden: bool
    # Set by error(); deliberately unassigned so hasattr() reports registration.
    on_error: Callable[..., Awaitable[Any]]

    def __init__(self, func: Callable[..., Awaitable[Any]], **attrs: Any) -> None:
        """Create a command from a coroutine function.

        Args:
            func: The coroutine function to run.
            **attrs: Command settings: `name`, `aliases`, `help`, `brief`,
                `description`, `enabled` and `hidden`. Settings given here are never
                overridden by a cog's `command_attrs`.

        Raises:
            TypeError: `func` is not a coroutine function.
        """
        if not inspect.iscoroutinefunction(func):
            raise TypeError("Commands must be coroutine functions")
        self.callback: Callable[..., Awaitable[Any]] = func
        # Keyword arguments given explicitly, which cog command_attrs never override.
        self._original_kwargs: dict[str, Any] = dict(attrs)
        self.name = attrs.get("name") or func.__name__
        self.aliases = list(attrs.get("aliases", ()))
        self.help = attrs.get("help") or inspect.getdoc(func) or ""
        self.brief = attrs.get("brief")
        self.description = attrs.get("description") or ""
        self.enabled = attrs.get("enabled", True)
        self.hidden = attrs.get("hidden", False)
        self.checks: list[Check] = list(getattr(func, "__commands_checks__", ()))
        self._buckets: CooldownMapping = getattr(
            func, "__commands_cooldown__", CooldownMapping(None)
        )
        self._max_concurrency: MaxConcurrency | None = getattr(
            func, "__commands_max_concurrency__", None
        )
        self.cog: Any = None
        self.parent: Group | None = None
        self.before_invoke_hook: Callable[..., Awaitable[Any]] | None = getattr(
            func, "__before_invoke__", None
        )
        self.after_invoke_hook: Callable[..., Awaitable[Any]] | None = getattr(
            func, "__after_invoke__", None
        )

    @property
    def error_handler(self) -> Callable[..., Awaitable[Any]] | None:
        """The local error handler registered with `error()`, or `None`.

        Setting it to a coroutine registers that handler; setting it to `None` removes
        the current one.
        """
        return getattr(self, "on_error", None)

    @error_handler.setter
    def error_handler(self, handler: Callable[..., Awaitable[Any]] | None) -> None:
        """Replace or remove the local error handler.

        Args:
            handler: The new handler, or `None` to remove it.
        """
        if handler is not None:
            self.on_error = handler
        elif "on_error" in self.__dict__:
            del self.on_error

    def _apply_cog_settings(self, settings: dict[str, Any]) -> None:
        """Apply a cog's `command_attrs` where this command set nothing itself."""
        for key, value in settings.items():
            if key not in self._original_kwargs and hasattr(self, key):
                setattr(self, key, value)

    def _copy_handlers(self, copied: Command) -> None:
        copied._original_kwargs = dict(self._original_kwargs)
        if self.has_error_handler():
            copied.on_error = self.on_error
        copied.before_invoke_hook = self.before_invoke_hook
        copied.after_invoke_hook = self.after_invoke_hook

    @property
    def qualified_name(self) -> str:
        """The full name, including parent group names, such as `"tag create"`."""
        return f"{self.parent.qualified_name} {self.name}" if self.parent else self.name

    @property
    def parents(self) -> list[Group]:
        """The groups this command is nested in, innermost first."""
        chain: list[Group] = []
        group = self.parent
        while group is not None:
            chain.append(group)
            group = group.parent
        return chain

    @property
    def root_parent(self) -> Group | None:
        """The outermost group this command is nested in, or `None` at top level."""
        chain = self.parents
        return chain[-1] if chain else None

    @property
    def full_parent_name(self) -> str:
        """The parent group names, outermost first, such as `"tag edit"`.

        An empty string for a top-level command.
        """
        return self.parent.qualified_name if self.parent else ""

    @property
    def signature(self) -> str:
        """The argument usage shown in help, such as `<member> [reason]`.

        Required parameters are shown in angle brackets and optional ones in square
        brackets.
        """
        params = list(self.clean_params.values())
        return " ".join(
            f"<{p.name}>" if p.default is inspect.Parameter.empty else f"[{p.name}]"
            for p in params
        )

    def _message_params(self) -> list[inspect.Parameter]:
        """The callback's parameters after the cog's `self` and the context."""
        params = list(inspect.signature(self.callback).parameters.values())
        skipped = 2 if _takes_self(self.callback) else 1
        return params[skipped:]

    @property
    def params(self) -> OrderedDict[str, inspect.Parameter]:
        """The parameters filled from the message, by name.

        The cog's `self` and the context parameter are left out.
        """
        return OrderedDict((param.name, param) for param in self._message_params())

    @property
    def clean_params(self) -> OrderedDict[str, inspect.Parameter]:
        """The parameters filled from the message, by name. Same as `params`."""
        return self.params

    @property
    def short_doc(self) -> str:
        """The one-line help description: `brief`, or else the first line of `help`."""
        if self.brief is not None:
            return self.brief
        return self.help.splitlines()[0] if self.help else ""

    def copy(self) -> "Command":
        """Return a copy of this command.

        The copy has the same settings, checks, error handler and hooks, and its own
        cooldown and concurrency state.

        Returns:
            The new command.
        """
        copied = type(self)(
            self.callback,
            name=self.name,
            aliases=self.aliases,
            help=self.help,
            brief=self.brief,
            description=self.description,
            enabled=self.enabled,
            hidden=self.hidden,
        )
        copied.checks = self.checks.copy()
        copied._buckets = self._buckets.copy()
        copied._max_concurrency = (
            self._max_concurrency.copy() if self._max_concurrency else None
        )
        self._copy_handlers(copied)
        return copied

    async def __call__(self, context: Context, /, *args: Any, **kwargs: Any) -> Any:
        """Call the callback directly, as `ctx.invoke()` does.

        Checks, cooldowns, argument conversion and hooks are skipped. The cog is
        passed first when the command belongs to one.

        Args:
            context: The context passed to the callback.
            *args: Positional arguments passed after the context.
            **kwargs: Keyword arguments passed to the callback.

        Returns:
            Whatever the callback returns.
        """
        if self.cog is not None:
            return await self.callback(self.cog, context, *args, **kwargs)
        return await self.callback(context, *args, **kwargs)

    def add_check(self, func: Check) -> None:
        """Add a check to this command.

        Args:
            func: A callable that takes the `Context` and returns a bool or an
                awaitable bool.
        """
        self.checks.append(func)

    def remove_check(self, func: Check) -> None:
        """Remove a check from this command. Does nothing if it isn't registered.

        Args:
            func: The check to remove.
        """
        try:
            self.checks.remove(func)
        except ValueError:
            pass

    def error(
        self, coro: Callable[..., Awaitable[Any]], /
    ) -> Callable[..., Awaitable[Any]]:
        """Register a coroutine as this command's local error handler.

        The handler receives `(ctx, error)`, or `(self, ctx, error)` when the command
        belongs to a cog. It runs first, then the cog's `cog_command_error`, and finally
        the bot's `on_command_error` as the catch-all, like the equivalent.

        Args:
            coro: The coroutine function to register.

        Returns:
            The coroutine, unchanged, so the decorator can be stacked.

        Raises:
            TypeError: `coro` is not a coroutine function.
        """
        if not inspect.iscoroutinefunction(coro):
            raise TypeError("The error handler must be a coroutine.")
        self.on_error = coro
        return coro

    def has_error_handler(self) -> bool:
        """Check whether a local error handler is registered.

        Returns:
            `True` if `error()` registered a handler for this command.
        """
        return hasattr(self, "on_error")

    async def dispatch_error(self, ctx: Context, error: CommandError, /) -> None:
        """Run this command's error handlers for a failed invocation.

        Calls the local handler, then the cog's `cog_command_error` when the cog
        overrides it, and always dispatches `on_command_error` last.

        Args:
            ctx: The context of the failed command.
            error: The command error.
        """
        ctx.command_failed = True
        cog = self.cog
        try:
            handler = getattr(self, "on_error", None)
            if handler is not None:
                if cog is not None and not inspect.ismethod(handler):
                    await handler(cog, ctx, error)
                else:
                    await handler(ctx, error)
            if cog is not None and getattr(cog, "has_error_handler", None):
                if cog.has_error_handler():
                    await cog.cog_command_error(ctx, error)
        finally:
            await ctx.bot._dispatch_command_error(ctx, error)

    def before_invoke(
        self, coro: Callable[..., Awaitable[Any]]
    ) -> Callable[..., Awaitable[Any]]:
        """Register a coroutine to run just before the callback.

        It runs after checks, cooldowns and argument parsing have passed, before the
        cog's `cog_before_invoke` and the bot's `before_invoke` hook. It receives
        the `Context`, or `(self, ctx)` when it is defined in a cog.

        Args:
            coro: The coroutine function to register.

        Returns:
            `coro`, unchanged.

        Raises:
            TypeError: `coro` is not a coroutine function.
        """
        if not inspect.iscoroutinefunction(coro):
            raise TypeError("The before-invoke hook must be a coroutine.")
        self.before_invoke_hook = coro
        return coro

    def after_invoke(
        self, coro: Callable[..., Awaitable[Any]]
    ) -> Callable[..., Awaitable[Any]]:
        """Register a coroutine to run after the callback.

        It runs even when the callback raises (check `ctx.command_failed`), before
        the cog's `cog_after_invoke` and the bot's `after_invoke` hook. It receives
        the `Context`, or `(self, ctx)` when it is defined in a cog.

        Args:
            coro: The coroutine function to register.

        Returns:
            `coro`, unchanged.

        Raises:
            TypeError: `coro` is not a coroutine function.
        """
        if not inspect.iscoroutinefunction(coro):
            raise TypeError("The after-invoke hook must be a coroutine.")
        self.after_invoke_hook = coro
        return coro

    async def _call_command_hook(
        self, hook: Callable[..., Awaitable[Any]], ctx: Context
    ) -> None:
        if self.cog is not None and not inspect.ismethod(hook):
            await hook(self.cog, ctx)
        else:
            await hook(ctx)

    def _cog_overrides(self, name: str) -> bool:
        overrides = getattr(self.cog, "_overrides_hook", None)
        return bool(overrides and overrides(name))

    async def _run_before_hooks(self, ctx: Context) -> None:
        """Run the command's, the cog's and the bot's before-invoke hooks, in order."""
        if self.before_invoke_hook is not None:
            await self._call_command_hook(self.before_invoke_hook, ctx)
        if self._cog_overrides("cog_before_invoke"):
            await self.cog.cog_before_invoke(ctx)
        if ctx.bot._before_invoke is not None:
            await ctx.bot._before_invoke(ctx)

    async def _run_after_hooks(self, ctx: Context) -> None:
        """Run the command's, the cog's and the bot's after-invoke hooks, in order."""
        if self.after_invoke_hook is not None:
            await self._call_command_hook(self.after_invoke_hook, ctx)
        if self._cog_overrides("cog_after_invoke"):
            await self.cog.cog_after_invoke(ctx)
        if ctx.bot._after_invoke is not None:
            await ctx.bot._after_invoke(ctx)

    async def can_run(self, ctx: Context) -> bool:
        """Check whether the command can run: `enabled`, then every check.

        A disabled command raises `DisabledCommand` before any check runs. Then the
        bot's global checks, the cog's `cog_check` and this command's checks run in
        that order and stop at the first failure. `ctx.command` is this command while
        they run and is put back afterwards, so checks called from the help command
        see the command being checked. Cooldowns are not considered.

        Args:
            ctx: The invocation context.

        Returns:
            `True` when every check passes.

        Raises:
            DisabledCommand: The command is disabled.
            CheckFailure: A global check, the cog check or a command check returned a
                false value.
            CommandError: A check raised a command error of its own, such as
                `MissingPermissions`.
        """
        if not self.enabled:
            raise DisabledCommand(f"{self.qualified_name} is disabled")
        previous = ctx.command
        ctx.command = self
        try:
            if not await ctx.bot.can_run(ctx):
                raise CheckFailure(
                    f"The global check functions for command {self.qualified_name} "
                    "failed."
                )
            local_checks: list[Check] = list(self.checks)
            if self._cog_overrides("cog_check"):
                local_checks.insert(0, self.cog.cog_check)
            for predicate in local_checks:
                if not await _maybe_await(predicate(ctx)):
                    raise CheckFailure(
                        f"The check functions for command {self.qualified_name} failed."
                    )
            return True
        finally:
            ctx.command = previous

    async def prepare(self, ctx: Context) -> None:
        """Get everything ready for the callback.

        In order: `can_run()` (the enabled flag and the checks), a concurrency
        slot, the cooldown, argument parsing and the before-invoke hooks. If a step
        after taking the slot fails, the slot is given back.

        Args:
            ctx: The invocation context.

        Raises:
            DisabledCommand: The command is disabled.
            CheckFailure: A check failed.
            MaxConcurrencyReached: The concurrency limit is reached and doesn't wait.
            CommandOnCooldown: The command is on cooldown for this bucket.
            UserInputError: An argument is missing or couldn't be converted.
        """
        ctx.command = self
        await self.can_run(ctx)
        if self._max_concurrency is not None:
            await self._max_concurrency.acquire(ctx.message)
        try:
            retry_after = self._buckets.update_rate_limit(ctx.message)
            if retry_after:
                raise CommandOnCooldown(self._buckets, retry_after)
            await self._parse_arguments(ctx)
            await self._run_before_hooks(ctx)
        except BaseException:
            await self._release_concurrency(ctx)
            raise

    async def _release_concurrency(self, ctx: Context) -> None:
        if self._max_concurrency is not None:
            await self._max_concurrency.release(ctx.message)

    async def _run_callback(self, ctx: Context) -> Any:
        """Run the prepared callback, then the after hooks, then free the slot."""
        try:
            try:
                return await self.callback(*ctx.args, **ctx.kwargs)
            except Exception:
                ctx.command_failed = True
                raise
            finally:
                await self._run_after_hooks(ctx)
        finally:
            await self._release_concurrency(ctx)

    async def _parse_arguments(self, ctx: Context) -> None:
        params = self._message_params()
        try:
            type_hints = get_type_hints(self.callback)
        except Exception:
            type_hints = {}
        call_args: list[Any] = [ctx] if self.cog is None else [self.cog, ctx]
        if ctx.view is None:
            raise RuntimeError("Command context is missing a parser view")
        view: StringView = ctx.view
        call_kwargs: dict[str, Any] = {}

        for param in params:
            if param.kind is inspect.Parameter.VAR_POSITIONAL:
                values = []
                while True:
                    arg = view.get_quoted_word()
                    if not arg:
                        break
                    values.append(
                        await run_converter(
                            ctx,
                            type_hints.get(param.name, param.annotation),
                            arg,
                            param,
                        )
                    )
                call_args.extend(values)
                continue

            if param.kind is inspect.Parameter.KEYWORD_ONLY:
                rest = view.read_rest().strip()
                if not rest and param.default is inspect.Parameter.empty:
                    raise MissingRequiredArgument(param)
                if rest:
                    call_kwargs[param.name] = await run_converter(
                        ctx, type_hints.get(param.name, param.annotation), rest, param
                    )
                continue

            converter = type_hints.get(param.name, param.annotation)
            if isinstance(converter, _Greedy):
                values = []
                while True:
                    old = view.index
                    arg = view.get_quoted_word()
                    if not arg:
                        break
                    try:
                        values.append(
                            await run_converter(ctx, converter.converter, arg, param)
                        )
                    except Exception:
                        view.index = old
                        break
                call_args.append(values)
                continue

            arg = view.get_quoted_word()
            if not arg:
                if param.default is inspect.Parameter.empty:
                    raise MissingRequiredArgument(param)
                call_args.append(param.default)
            else:
                call_args.append(await run_converter(ctx, converter, arg, param))

        ctx.args = call_args
        ctx.kwargs = call_kwargs

    async def invoke(self, ctx: Context) -> Any:
        """Run the command: checks, cooldowns, argument parsing, hooks and the callback.

        Order: `prepare()` (checks, concurrency, cooldown, parsing, then the
        command's, cog's and bot's before-invoke hooks), the callback, then the
        command's, cog's and bot's after-invoke hooks, which run even if the
        callback fails.

        Args:
            ctx: The invocation context. Its `view` must be positioned after the
                command name.

        Returns:
            Whatever the callback returns.

        Raises:
            CommandError: Any command error from the steps above, such as
                `CheckFailure` or `MissingRequiredArgument`.
            CommandInvokeError: The callback, a check or a hook raised an exception
                that isn't a `CommandError`.
        """
        ctx.command = self
        ctx._mark_arguments_start()

        async def run() -> Any:
            await self.prepare(ctx)
            return await self._run_callback(ctx)

        return await _report_errors(ctx, run)

    async def _run_unchecked(self, ctx: Context, *, call_hooks: bool) -> Any:
        """Run the callback with the parsed arguments, skipping checks and cooldowns.

        Errors propagate unchanged. With `call_hooks`, the after hooks run even when
        the callback fails.
        """
        try:
            return await self.callback(*ctx.args, **ctx.kwargs)
        except Exception:
            ctx.command_failed = True
            raise
        finally:
            if call_hooks:
                await self._run_after_hooks(ctx)

    async def reinvoke(self, ctx: Context, /, *, call_hooks: bool = False) -> Any:
        """Run the command again without its checks, cooldowns or error handlers.

        The arguments are parsed again from `ctx.view`, which must be positioned
        after the command name. `Context.reinvoke()` positions it for you, so call
        that instead of this in most cases.

        Unlike `invoke()`, the enabled flag, checks, cooldowns and concurrency limit
        are skipped, nothing goes to the error handlers, and an exception from the
        callback is raised as it is instead of wrapped in `CommandInvokeError`.

        Args:
            ctx: The invocation context.
            call_hooks: Whether to run the command's, cog's and bot's before-invoke
                and after-invoke hooks around the callback.

        Returns:
            Whatever the callback returns.

        Raises:
            UserInputError: An argument is missing or couldn't be converted.
            Exception: Whatever the callback or a hook raises.
        """
        ctx.command = self
        ctx._mark_arguments_start()
        await self._parse_arguments(ctx)
        if call_hooks:
            await self._run_before_hooks(ctx)
        return await self._run_unchecked(ctx, call_hooks=call_hooks)


class GroupMixin:
    """Registration and lookup of commands, shared by `Bot` and `Group`.

    Attributes:
        all_commands: Every registered command keyed by name and by each alias, so
            a command with aliases appears more than once. Keys are case-folded
            when `case_insensitive` is on.
    """

    def __init__(self) -> None:
        """Create an empty command registry."""
        self.all_commands: OrderedDict[str, Command] = OrderedDict()
        self._case_insensitive: bool = False

    @property
    def case_insensitive(self) -> bool:
        """Whether command names and aliases are matched without regard to case.

        Setting it applies the rule to nested groups too, and raises
        `CommandRegistrationError` if two existing names would then clash.
        """
        return self._case_insensitive

    @case_insensitive.setter
    def case_insensitive(self, value: bool) -> None:
        """Apply a case rule to this registry and its nested groups.

        Args:
            value: Whether command names should ignore letter case.

        Raises:
            CommandRegistrationError: Existing names would collide.
        """
        enabled = bool(value)
        self._validate_case_rule(enabled)
        self._apply_case_rule(enabled)

    def _command_key(self, name: str) -> str:
        return name.casefold() if self.case_insensitive else name

    @staticmethod
    def _describe_command(command: Command) -> str:
        callback = command.callback
        source = inspect.getsourcefile(callback) or "<unknown file>"
        line = getattr(getattr(callback, "__code__", None), "co_firstlineno", "?")
        return f"{callback.__module__}.{callback.__qualname__} ({source}:{line})"

    def _raise_collision(self, name: str, incoming: Command, existing: Command) -> None:
        container = self.qualified_name if isinstance(self, Group) else "bot"
        raise CommandRegistrationError(
            f"Command name {name!r} conflicts in {container}: "
            f"{self._describe_command(incoming)} conflicts with "
            f"{self._describe_command(existing)}"
        )

    def _checked_mapping(
        self, commands: list[Command], insensitive: bool
    ) -> OrderedDict[str, Command]:
        mapping: OrderedDict[str, Command] = OrderedDict()
        for command in commands:
            for name in (command.name, *command.aliases):
                key = name.casefold() if insensitive else name
                existing = mapping.get(key)
                if existing is not None:
                    self._raise_collision(name, command, existing)
                mapping[key] = command
        return mapping

    def _validate_case_rule(self, insensitive: bool) -> None:
        self._checked_mapping(self.commands, insensitive)
        for command in self.commands:
            if isinstance(command, Group):
                command._validate_case_rule(insensitive)

    def _apply_case_rule(self, insensitive: bool) -> None:
        self.all_commands = self._checked_mapping(self.commands, insensitive)
        self._case_insensitive = insensitive
        for command in self.commands:
            if isinstance(command, Group):
                command._apply_case_rule(insensitive)

    def _check_command(
        self, command: Command, mapping: OrderedDict[str, Command]
    ) -> None:
        if isinstance(command, Group):
            command._validate_case_rule(self.case_insensitive)
        self._checked_mapping(
            [*dict.fromkeys(mapping.values()), command], self.case_insensitive
        )

    @property
    def commands(self) -> list[Command]:
        """The unique registered commands, each listed once."""
        return list(dict.fromkeys(self.all_commands.values()))

    def add_command(self, command: Command) -> None:
        """Register a command under its name and aliases.

        Args:
            command: The command to add. Added to a group, its `parent` becomes that
                group.

        Raises:
            CommandRegistrationError: A name or alias is already registered.
        """
        self._check_command(command, self.all_commands)
        if isinstance(self, Group):
            command.parent = self
        if isinstance(command, Group):
            command._apply_case_rule(self.case_insensitive)
        for name in (command.name, *command.aliases):
            self.all_commands[self._command_key(name)] = command

    def remove_command(self, name: str) -> Command | None:
        """Unregister a command and all its aliases.

        Args:
            name: The name or an alias of the command.

        Returns:
            The removed command, or `None` if no command had that name.
        """
        command = self.all_commands.get(self._command_key(name))
        if command:
            for key, registered in list(self.all_commands.items()):
                if registered is command:
                    self.all_commands.pop(key)
        return command

    def get_command(self, name: str) -> Command | None:
        """Find a command by name or alias.

        Subcommands can be reached with a space-separated path, such as
        `"tag create"`.

        Args:
            name: The command name or path.

        Returns:
            The command, or `None` if it isn't found.
        """
        current: Command | None = None
        mapping: GroupMixin = self
        for part in name.split():
            current = mapping.all_commands.get(mapping._command_key(part))
            if current is None:
                return None
            if isinstance(current, Group):
                mapping = current
        return current

    def walk_commands(self) -> list[Command]:
        """Return every command, including the subcommands of groups, recursively.

        Returns:
            The commands, each group followed by its subcommands.
        """
        out: list[Command] = []
        for command in self.commands:
            out.append(command)
            if isinstance(command, Group):
                out.extend(command.walk_commands())
        return out

    def command(
        self, *args: Any, **kwargs: Any
    ) -> Callable[[Callable[..., Awaitable[Any]]], Command]:
        """A decorator that creates a command and registers it here.

        Args:
            *args: Positional arguments for `command()`, such as the name.
            **kwargs: Keyword arguments for `command()`, such as `aliases` or `cls`.

        Returns:
            A decorator that turns a coroutine function into a registered `Command`.
        """

        def decorator(func: Callable[..., Awaitable[Any]]) -> Command:
            cmd = command(*args, **kwargs)(func)
            self.add_command(cmd)
            return cmd

        return decorator

    def group(
        self, *args: Any, **kwargs: Any
    ) -> Callable[[Callable[..., Awaitable[Any]]], "Group"]:
        """A decorator that creates a command group and registers it here.

        Args:
            *args: Positional arguments for `group()`, such as the name.
            **kwargs: Keyword arguments for `group()`, such as `aliases` or
                `invoke_without_command`.

        Returns:
            A decorator that turns a coroutine function into a registered `Group`.
        """

        def decorator(func: Callable[..., Awaitable[Any]]) -> Group:
            cmd = group(*args, **kwargs)(func)
            self.add_command(cmd)
            return cmd

        return decorator


class Group(GroupMixin, Command):
    """A command that has subcommands.

    When invoked, the word after the group name is looked up among its subcommands.

    - With `invoke_without_command=False` (the default), the group is prepared
      (checks, cooldown, arguments, hooks) and its callback runs first, then the
      matched subcommand, if any. `ctx.invoked_subcommand` tells the callback
      whether one will run.
    - With `invoke_without_command=True`, a matched subcommand runs on its own,
      without the group's checks or callback. The group's callback runs only when
      no subcommand matches.

    Attributes:
        invoke_without_command: Whether the group's callback runs only when no
            subcommand matches.
    """

    invoke_without_command: bool

    def __init__(self, func: Callable[..., Awaitable[Any]], **attrs: Any) -> None:
        """Create a group from a coroutine function.

        Args:
            func: The coroutine function run when the group itself is invoked.
            **attrs: Command settings as for `Command`, plus `invoke_without_command`.

        Raises:
            TypeError: `func` is not a coroutine function.
        """
        GroupMixin.__init__(self)
        Command.__init__(self, func, **attrs)
        self.invoke_without_command = attrs.get("invoke_without_command", False)

    def copy(self) -> "Group":
        """Return a copy of this group and copies of all its subcommands.

        Returns:
            The new group.
        """
        copied = type(self)(
            self.callback,
            name=self.name,
            aliases=self.aliases,
            help=self.help,
            brief=self.brief,
            description=self.description,
            enabled=self.enabled,
            hidden=self.hidden,
            invoke_without_command=self.invoke_without_command,
        )
        copied.checks = self.checks.copy()
        copied._buckets = self._buckets.copy()
        copied._max_concurrency = (
            self._max_concurrency.copy() if self._max_concurrency else None
        )
        self._copy_handlers(copied)
        for command in self.commands:
            copied.add_command(command.copy())
        return copied

    async def invoke(self, ctx: Context) -> Any:
        """Run the group's callback and/or the matching subcommand.

        Sets `ctx.subcommand_passed` (the word after the group name) and
        `ctx.invoked_subcommand` (the matching subcommand, or `None`) before the
        group's callback runs. See the class description for the order.

        Args:
            ctx: The invocation context. Its `view` must be positioned after the group
                name.

        Returns:
            Whatever the subcommand returns, or the group callback's result when no
            subcommand ran.

        Raises:
            CommandError: The group or the subcommand failed; see
                `Command.invoke()`.
        """
        if ctx.view is None:
            raise RuntimeError("Command context is missing a parser view")
        view = ctx.view
        group_runs_first = not self.invoke_without_command
        ctx.command = self
        ctx._mark_arguments_start()
        if group_runs_first:
            await _report_errors(ctx, lambda: self.prepare(ctx))

        view.skip_ws()
        word_start = view.index
        trigger = view.get_word()
        subcommand = (
            self.all_commands.get(self._command_key(trigger)) if trigger else None
        )
        ctx.subcommand_passed = trigger or None
        ctx.invoked_subcommand = subcommand

        result: Any = None
        if group_runs_first:
            ctx.command = self
            result = await _report_errors(ctx, lambda: self._run_callback(ctx))
        if subcommand is not None:
            ctx.invoked_parents.append(ctx.invoked_with or self.name)
            ctx.invoked_with = trigger
            return await subcommand.invoke(ctx)
        if group_runs_first:
            return result
        view.index = word_start
        return await super().invoke(ctx)

    async def reinvoke(self, ctx: Context, /, *, call_hooks: bool = False) -> Any:
        """Run the group and/or the matching subcommand again, without checks.

        Follows the same order as `invoke()`, but skips the enabled flag, checks,
        cooldowns, concurrency limits and error handlers, like
        `Command.reinvoke()`.

        Args:
            ctx: The invocation context. Its `view` must be positioned after the group
                name.
            call_hooks: Whether to run the before-invoke and after-invoke hooks
                around each callback that runs.

        Returns:
            Whatever the subcommand returns, or the group callback's result when no
            subcommand ran.

        Raises:
            UserInputError: An argument is missing or couldn't be converted.
            Exception: Whatever a callback or a hook raises.
        """
        if ctx.view is None:
            raise RuntimeError("Command context is missing a parser view")
        view = ctx.view
        group_runs_first = not self.invoke_without_command
        ctx.command = self
        ctx._mark_arguments_start()
        if group_runs_first:
            await self._parse_arguments(ctx)
            if call_hooks:
                await self._run_before_hooks(ctx)

        view.skip_ws()
        word_start = view.index
        trigger = view.get_word()
        subcommand = (
            self.all_commands.get(self._command_key(trigger)) if trigger else None
        )
        ctx.subcommand_passed = trigger or None
        ctx.invoked_subcommand = subcommand

        result: Any = None
        if group_runs_first:
            result = await self._run_unchecked(ctx, call_hooks=call_hooks)
        if subcommand is not None:
            ctx.invoked_parents.append(ctx.invoked_with or self.name)
            ctx.invoked_with = trigger
            return await subcommand.reinvoke(ctx, call_hooks=call_hooks)
        if group_runs_first:
            return result
        view.index = word_start
        return await super().reinvoke(ctx, call_hooks=call_hooks)


def command(
    name: str | None = None, cls: type[Command] | None = None, **attrs: Any
) -> Callable[[Callable[..., Awaitable[Any]]], Command]:
    """A decorator that turns a coroutine function into a `Command`.

    The command still has to be registered with `Bot.add_command()`, or defined in a
    cog. Use `Bot.command()` to create and register in one step.

    Args:
        name: The command name. Defaults to the function name.
        cls: The class to create, `Command` by default.
        **attrs: Command settings, such as `aliases`, `help`, `brief`,
            `description`, `enabled` and `hidden`.

    Returns:
        A decorator that returns the new command.
    """

    def decorator(func: Callable[..., Awaitable[Any]]) -> Command:
        klass = cls or Command
        return klass(func, name=name, **attrs)

    return decorator


def group(
    name: str | None = None, **attrs: Any
) -> Callable[[Callable[..., Awaitable[Any]]], Group]:
    """A decorator that turns a coroutine function into a `Group`.

    Args:
        name: The group name. Defaults to the function name.
        **attrs: Group settings, such as `aliases` or `invoke_without_command`.

    Returns:
        A decorator that returns the new group.
    """
    return command(name=name, cls=Group, **attrs)  # type: ignore[return-value]


def check(predicate: Check) -> Callable[[Any], Any]:
    """A decorator that adds a check to a command.

    The predicate receives the `Context` and returns a bool, or an awaitable bool.
    It can be applied above or below the command decorator.

    If the predicate returns a false value, `CheckFailure` is raised. If it raises a
    `CommandError` (such as `MissingPermissions`), that error is reported as is;
    any other exception is wrapped in `CommandInvokeError`.

    Args:
        predicate: The check function.

    Returns:
        A decorator that adds the check and returns the command or function.
    """

    def decorator(func: Any) -> Any:
        if isinstance(func, Command):
            func.checks.append(predicate)
        else:
            checks = getattr(func, "__commands_checks__", [])
            checks.append(predicate)
            func.__commands_checks__ = checks
        return func

    return decorator


def check_any(*checks: Check) -> Callable[[Any], Any]:
    """A decorator that passes if at least one of the given checks passes.

    Exceptions raised by the individual checks are ignored.

    Raises `CheckFailure` when every check fails.

    Args:
        *checks: Check predicates, taking the `Context` and returning a bool or an
            awaitable bool.

    Returns:
        A decorator that adds the combined check.
    """

    async def predicate(ctx: Context) -> bool:
        for pred in checks:
            try:
                if await _maybe_await(pred(ctx)):
                    return True
            except Exception:
                pass
        return False

    return check(predicate)


async def _member_has_role(
    ctx: Context, user_id: int, items: tuple[int | str, ...]
) -> bool:
    if ctx.message.guild_id is None:
        return False
    http = ctx.message._http
    if http is None:
        raise RuntimeError("HTTPClient is required to check roles")
    member = await http.get_guild_member(ctx.message.guild_id, user_id)
    role_ids = {int(role_id) for role_id in member.get("roles", [])}
    roles = await http.get_guild_roles(ctx.message.guild_id)
    names = {role["name"] for role in roles if int(role["id"]) in role_ids}
    return any(
        (isinstance(item, int) and item in role_ids)
        or (
            isinstance(item, str)
            and (item in names or item in {str(r) for r in role_ids})
        )
        for item in items
    )


def has_role(item: int | str) -> Callable[[Any], Any]:
    """A decorator that requires the author to have a role.

    The author's member and the guild's roles are fetched over HTTP on every
    invocation.

    Raises `CheckFailure` when the author lacks the role or the command is used in a
    direct message.

    Args:
        item: The role ID (`int`), or the role name or ID as a string. Names are
            matched exactly, including case.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return await _member_has_role(ctx, ctx.author.id, (item,))

    return check(predicate)


def has_any_role(*items: int | str) -> Callable[[Any], Any]:
    """A decorator that requires the author to have at least one of several roles.

    Works like `has_role()`. Raises `CheckFailure` when the author has none of the
    roles or the command is used in a direct message.

    Args:
        *items: Role IDs (`int`), or role names or IDs as strings.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return await _member_has_role(ctx, ctx.author.id, items)

    return check(predicate)


async def _check_fluxer_permissions(
    ctx: Context,
    user_id: int,
    perms: dict[str, bool],
    *,
    guild_only: bool = False,
) -> bool:
    unknown = set(name for name in perms if name.upper() not in Permissions.__members__)
    if unknown:
        raise ValueError(f"Unknown permissions: {', '.join(sorted(unknown))}")
    if ctx.message.guild_id is None:
        return False
    http = ctx.message._http
    if http is None:
        raise RuntimeError("HTTPClient is required to check permissions")
    guild, member, roles = await asyncio.gather(
        http.get_guild(ctx.message.guild_id),
        http.get_guild_member(ctx.message.guild_id, user_id),
        http.get_guild_roles(ctx.message.guild_id),
    )
    channel = None if guild_only else await http.get_channel(ctx.message.channel_id)
    computed = _effective_permissions(guild, member, roles, user_id, channel)
    missing = [
        name
        for name, required in perms.items()
        if bool(computed & Permissions[name.upper()]) != required
    ]
    if missing:
        raise MissingPermissions(missing)
    return True


def has_permissions(**perms: bool) -> Callable[[Any], Any]:
    """A decorator that requires the author to have permissions in the channel.

    Permissions are computed from the author's roles and the channel's permission
    overwrites, using the guild, member, roles and channel fetched over HTTP on every
    invocation.

    Raises `MissingPermissions` listing every failing permission, or `CheckFailure`
    when the command is used in a direct message.

    Args:
        **perms: Permission names set to `True` (must have) or `False` (must not
            have), for example `manage_messages=True`. Unknown names raise
            `ValueError` when the check runs, reported as `CommandInvokeError`.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return await _check_fluxer_permissions(ctx, ctx.author.id, perms)

    return check(predicate)


def has_guild_permissions(**perms: bool) -> Callable[[Any], Any]:
    """A decorator that requires the author to have guild-wide permissions.

    Like `has_permissions()`, but channel overwrites are ignored.

    Raises `MissingPermissions`, or `CheckFailure` in a direct message.

    Args:
        **perms: Permission names set to `True` (must have) or `False` (must not
            have). Unknown names raise `ValueError` when the check runs.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return await _check_fluxer_permissions(
            ctx, ctx.author.id, perms, guild_only=True
        )

    return check(predicate)


def bot_has_permissions(**perms: bool) -> Callable[[Any], Any]:
    """A decorator that requires the bot to have permissions in the channel.

    Like `has_permissions()`, but for the bot's own member.

    Raises `MissingPermissions` (not `BotMissingPermissions`), or `CheckFailure` in
    a direct message or before the bot has logged in.

    Args:
        **perms: Permission names set to `True` (must have) or `False` (must not
            have). Unknown names raise `ValueError` when the check runs.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return ctx.bot.user is not None and await _check_fluxer_permissions(
            ctx, ctx.bot.user.id, perms
        )

    return check(predicate)


def bot_has_guild_permissions(**perms: bool) -> Callable[[Any], Any]:
    """A decorator that requires the bot to have guild-wide permissions.

    Like `bot_has_permissions()`, but channel overwrites are ignored.

    Raises `MissingPermissions`, or `CheckFailure` in a direct message or before the
    bot has logged in.

    Args:
        **perms: Permission names set to `True` (must have) or `False` (must not
            have). Unknown names raise `ValueError` when the check runs.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return ctx.bot.user is not None and await _check_fluxer_permissions(
            ctx, ctx.bot.user.id, perms, guild_only=True
        )

    return check(predicate)


def bot_has_role(item: int | str) -> Callable[[Any], Any]:
    """A decorator that requires the bot to have a role.

    Like `has_role()`, but for the bot's own member. Raises `CheckFailure`.

    Args:
        item: The role ID (`int`), or the role name or ID as a string.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return ctx.bot.user is not None and await _member_has_role(
            ctx, ctx.bot.user.id, (item,)
        )

    return check(predicate)


def bot_has_any_role(*items: int | str) -> Callable[[Any], Any]:
    """A decorator that requires the bot to have at least one of several roles.

    Like `has_any_role()`, but for the bot's own member. Raises `CheckFailure`.

    Args:
        *items: Role IDs (`int`), or role names or IDs as strings.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return ctx.bot.user is not None and await _member_has_role(
            ctx, ctx.bot.user.id, items
        )

    return check(predicate)


def is_nsfw() -> Callable[[Any], Any]:
    """A decorator that only allows the command in NSFW channels.

    Raises `CheckFailure` when the channel isn't marked NSFW or isn't cached.

    Returns:
        A decorator that adds the check.
    """
    return check(lambda ctx: bool(getattr(ctx.channel, "nsfw", False)))


def guild_only() -> Callable[[Any], Any]:
    """A decorator that only allows the command in guilds.

    Raises `CheckFailure` when `ctx.guild` is `None`: in direct messages, and also
    when the guild isn't cached.

    Returns:
        A decorator that adds the check.
    """
    return check(lambda ctx: ctx.guild is not None)


def dm_only() -> Callable[[Any], Any]:
    """A decorator that only allows the command in direct messages.

    Raises `CheckFailure` when the command is used in a cached guild. It passes
    whenever `ctx.guild` is `None`, including in a guild that isn't cached.

    Returns:
        A decorator that adds the check.
    """
    return check(lambda ctx: ctx.guild is None)


def is_owner() -> Callable[[Any], Any]:
    """A decorator that only allows the bot's owners to use the command.

    Uses `Bot.is_owner()`. Raises `CheckFailure` for anyone else.

    Returns:
        A decorator that adds the check.
    """

    async def predicate(ctx: Context) -> bool:
        return await ctx.bot.is_owner(ctx.author)

    return check(predicate)


def cooldown(
    rate: int, per: float, type: BucketType = BucketType.default
) -> Callable[[Any], Any]:
    """A decorator that limits how often a command can be used.

    The limit is local to the bot process and unrelated to Fluxer's HTTP rate
    limits. Raises `CommandOnCooldown` when a bucket has used all its uses for the
    current window.

    Args:
        rate: The number of uses allowed per window.
        per: The length of the window, in seconds.
        type: How uses are grouped into buckets, such as per user or per channel.

    Returns:
        A decorator that sets the command's cooldown.
    """

    def decorator(func: Any) -> Any:
        mapping = CooldownMapping.from_cooldown(rate, per, type)
        if isinstance(func, Command):
            func._buckets = mapping
        else:
            func.__commands_cooldown__ = mapping
        return func

    return decorator


def max_concurrency(
    number: int, per: BucketType = BucketType.default, *, wait: bool = False
) -> Callable[[Any], Any]:
    """A decorator that limits how many invocations of a command run at once.

    Args:
        number: The most invocations that may run at once in one bucket.
        per: How invocations are grouped into buckets.
        wait: Whether extra invocations wait for a free slot. When `False` they
            fail with `MaxConcurrencyReached`.

    Returns:
        A decorator that sets the command's concurrency limit.
    """

    def decorator(func: Any) -> Any:
        value = MaxConcurrency(number, per, wait=wait)
        if isinstance(func, Command):
            func._max_concurrency = value
        else:
            func.__commands_max_concurrency__ = value
        return func

    return decorator


def _hook_decorator(
    attribute: str, hook: Callable[..., Awaitable[Any]]
) -> Callable[[Any], Any]:
    """Build a decorator that attaches `hook` to a command or its callback."""
    if not inspect.iscoroutinefunction(hook):
        raise TypeError("The hook must be a coroutine.")

    def decorator(func: Any) -> Any:
        if isinstance(func, Command):
            if attribute == "__before_invoke__":
                func.before_invoke(hook)
            else:
                func.after_invoke(hook)
        else:
            setattr(func, attribute, hook)
        return func

    return decorator


def before_invoke(hook: Callable[..., Awaitable[Any]]) -> Callable[[Any], Any]:
    """A decorator that gives a command a before-invoke hook.

    Same as `Command.before_invoke(hook)`, but usable above or below the
    `command()` decorator, so one hook can be shared by several commands:

    ```python
    async def record_usage(ctx):
        print(ctx.author, "used", ctx.command)

    @bot.command()
    @commands.before_invoke(record_usage)
    async def ping(ctx):
        await ctx.send("Pong!")
    ```

    Args:
        hook: The coroutine to run before the command's callback.

    Returns:
        A decorator for a command or a command callback.

    Raises:
        TypeError: `hook` is not a coroutine function.
    """
    return _hook_decorator("__before_invoke__", hook)


def after_invoke(hook: Callable[..., Awaitable[Any]]) -> Callable[[Any], Any]:
    """A decorator that gives a command an after-invoke hook.

    Same as `Command.after_invoke(hook)`, but usable above or below the
    `command()` decorator. See `before_invoke()`.

    Args:
        hook: The coroutine to run after the command's callback.

    Returns:
        A decorator for a command or a command callback.

    Raises:
        TypeError: `hook` is not a coroutine function.
    """
    return _hook_decorator("__after_invoke__", hook)


__all__ = (
    "Command",
    "GroupMixin",
    "Group",
    "command",
    "group",
    "check",
    "check_any",
    "has_role",
    "has_any_role",
    "has_permissions",
    "has_guild_permissions",
    "bot_has_permissions",
    "bot_has_guild_permissions",
    "bot_has_role",
    "bot_has_any_role",
    "is_nsfw",
    "guild_only",
    "dm_only",
    "is_owner",
    "cooldown",
    "max_concurrency",
    "before_invoke",
    "after_invoke",
)
