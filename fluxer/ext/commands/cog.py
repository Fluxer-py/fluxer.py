"""Cogs: classes that group related commands, listeners and state."""

from __future__ import annotations

import inspect
from typing import Any, Awaitable, Callable, cast

from .core import Command, command


class CogMeta(type):
    """The metaclass of `Cog`, which collects its commands and listeners.

    Commands and `Cog.listener()` methods defined in the class body (or a base
    class) are gathered when the class is created. An attribute a subclass redefines
    replaces the base class's command or listener of that name. Pass
    `command_attrs` in the class statement to give every command of the cog default
    attributes:

    ```python
    class Admin(commands.Cog, command_attrs={"hidden": True}):
        ...
    ```
    """

    def __new__(
        mcls: type[CogMeta],
        name: str,
        bases: tuple[type, ...],
        attrs: dict[str, Any],
        **kwargs: Any,
    ) -> "CogMeta":
        """Create the cog class and collect its commands and listeners.

        Args:
            name: The class name.
            bases: The base classes.
            attrs: The class namespace.
            **kwargs: Class keywords; `command_attrs` is a dict of command attributes,
                such as `hidden=True`, applied to every command of the cog that does not
                set them itself.

        Returns:
            The new class.

        Raises:
            TypeError: A command or listener attribute starts with `cog_` or `bot_`,
                which are reserved for the cog's special methods, or a command is
                wrapped in `staticmethod`.
        """
        settings = dict(kwargs.pop("command_attrs", {}))
        # Keyed by attribute name, so a subclass attribute replaces the base's.
        commands: dict[str, Command] = {}
        listeners: dict[str, str] = {}
        cls = super().__new__(mcls, name, bases, attrs)
        for base in reversed(cls.__mro__):
            for attr_name, value in base.__dict__.items():
                commands.pop(attr_name, None)
                listeners.pop(attr_name, None)
                if isinstance(value, staticmethod) and isinstance(
                    value.__func__, Command
                ):
                    raise TypeError(
                        f"Command {base.__name__}.{attr_name} must not be a "
                        "staticmethod"
                    )
                listener_name = getattr(value, "__cog_listener_name__", None)
                if not isinstance(value, Command) and not listener_name:
                    continue
                if attr_name.startswith(("cog_", "bot_")):
                    raise TypeError(
                        "Commands and listeners must not start with cog_ or bot_ "
                        f"(in {base.__name__}.{attr_name})"
                    )
                if isinstance(value, Command):
                    if value.parent is None:
                        commands[attr_name] = value
                elif listener_name:
                    listeners[attr_name] = listener_name
        cls.__cog_commands__ = list(commands.values())  # type: ignore[attr-defined]
        cls.__cog_listeners__ = [  # type: ignore[attr-defined]
            (event, attr_name) for attr_name, event in listeners.items()
        ]
        cls.__cog_settings__ = settings  # type: ignore[attr-defined]
        return cls


class Cog(metaclass=CogMeta):
    """The base class for cogs, which group commands, listeners and shared state.

    Subclass it, define commands with `commands.command()` and listeners with
    `Cog.listener()`, then register an instance with `Bot.add_cog()`. The bot binds a
    copy of every command to that instance.

    Attributes:
        bot: The bot passed to the constructor, or `None`.
    """

    __cog_commands__: list[Command]
    __cog_listeners__: list[tuple[str, str]]

    def __init__(self, bot: Any | None = None) -> None:
        """Create the cog.

        Args:
            bot: The bot the cog belongs to, stored as `self.bot`.
        """
        self.bot: Any | None = bot

    command = staticmethod(command)

    @classmethod
    def listener(cls, name: str | None = None) -> Callable[[Any], Any]:
        """Mark a method as an event listener.

        The listener is added when the cog is added and removed when it is removed. It
        runs alongside any other listeners for the same event.

        Args:
            name: The event to listen to, such as `"on_message"`. Defaults to the
                method's name.

        Returns:
            A decorator that marks the method and returns it unchanged.

        Raises:
            TypeError: `name` is not a string (for example `@Cog.listener` written
                without parentheses), or the decorated method isn't a coroutine
                function.
        """
        if name is not None and not isinstance(name, str):
            raise TypeError(
                f"Cog.listener expected str but received {type(name).__name__!r}; "
                "use @Cog.listener() with parentheses"
            )

        def decorator(func: Any) -> Any:
            target = func.__func__ if isinstance(func, staticmethod) else func
            if not inspect.iscoroutinefunction(target):
                raise TypeError("Listener function must be a coroutine function")
            setattr(func, "__cog_listener_name__", name or func.__name__)
            return func

        return decorator

    @property
    def qualified_name(self) -> str:
        """The cog's name, which is its class name."""
        return self.__class__.__name__

    @property
    def description(self) -> str:
        """The cog's own docstring, shown by the help command.

        An empty string when the cog class has none. A parent class's docstring is not
        inherited.
        """
        own = type(self).__dict__.get("__doc__")
        return inspect.cleandoc(own) if isinstance(own, str) else ""

    def get_commands(self) -> list[Command]:
        """Return the top-level commands defined in the cog class.

        Subcommands are not included; use `walk_commands()` for those.

        Returns:
            The cog's commands.
        """
        return list(self.__cog_commands__)

    def walk_commands(self) -> list[Command]:
        """Return every command in the cog, including subcommands of groups.

        Returns:
            The commands, each group followed by its subcommands.
        """
        out: list[Command] = []
        for cmd in self.get_commands():
            out.append(cmd)
            if hasattr(cmd, "walk_commands"):
                out.extend(cast(Any, cmd).walk_commands())
        return out

    def get_listeners(self) -> list[tuple[str, Any]]:
        """Return the cog's event listeners.

        Returns:
            `(event_name, bound_method)` pairs.
        """
        return [
            (name, getattr(self, method_name))
            for name, method_name in self.__cog_listeners__
        ]

    async def cog_load(self) -> None:
        """Run when the cog is added to a bot. Override it for async setup.

        `Bot.add_cog()` awaits it after checking the command names and before
        registering anything, so when it raises, nothing of the cog is added.
        """
        pass

    async def cog_unload(self) -> None:
        """Run when the cog is removed from a bot. Override it for cleanup.

        `Bot.remove_cog()` awaits it after the cog's commands, listeners and global
        checks are removed, and removes them even if it raises.
        """
        pass

    async def cog_command_error(self, ctx: Any, error: Exception) -> None:
        """Handle errors from this cog's commands; override it to use it.

        Runs after the command's own `@command.error` handler and before the bot's
        `on_command_error`.

        Args:
            ctx: The context of the failed command.
            error: The command error.
        """

    def has_error_handler(self) -> bool:
        """Check whether this cog overrides `cog_command_error`.

        Returns:
            `True` if the cog has its own command error handler.
        """
        return type(self).cog_command_error is not Cog.cog_command_error

    def _overrides_hook(self, name: str) -> bool:
        """Whether this cog's class replaces the base `Cog` method `name`."""
        return getattr(type(self), name, None) is not getattr(Cog, name, None)

    def cog_check(self, ctx: Any) -> bool | Awaitable[bool]:
        """A check for every command and subcommand of this cog; override it to use it.

        It runs after the bot's global checks and before the command's own checks, and
        also when the help command decides which commands to show. It may be a
        coroutine. A false result raises `CheckFailure`; it can also raise a
        `CommandError` of its own.

        Args:
            ctx: The invocation context.

        Returns:
            Whether the command may run. The default allows everything.
        """
        return True

    def bot_check(self, ctx: Any) -> bool | Awaitable[bool]:
        """A global check added with the cog; override it to use it.

        While the cog is loaded it works like a check registered with `Bot.check()`,
        so it guards every command of the bot, not only this cog's. It may be a
        coroutine.

        Args:
            ctx: The invocation context.

        Returns:
            Whether the command may run. The default allows everything.
        """
        return True

    def bot_check_once(self, ctx: Any) -> bool | Awaitable[bool]:
        """A once-per-invocation global check added with the cog; override it to use it.

        While the cog is loaded it works like a check registered with
        `Bot.check_once()`: it runs once per message for every command of the bot,
        before the command is prepared. It may be a coroutine.

        Args:
            ctx: The invocation context.

        Returns:
            Whether the command may run. The default allows everything.
        """
        return True

    async def cog_before_invoke(self, ctx: Any) -> None:
        """A hook for running code before each of this cog's commands.

        Override it in your cog. It runs after the checks, cooldown and argument
        parsing have passed, after the command's own `before_invoke` hook and
        before the bot's.

        Args:
            ctx: The context of the command about to run.
        """
        pass

    async def cog_after_invoke(self, ctx: Any) -> None:
        """A hook for running code after each of this cog's commands.

        Override it in your cog. It runs even when the command failed (check
        `ctx.command_failed`), after the command's own `after_invoke` hook and
        before the bot's.

        Args:
            ctx: The context of the command that ran.
        """
        pass


__all__ = ("CogMeta", "Cog")
