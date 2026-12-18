---
icon: lucide/badge-question-mark
---

# Choosing Between Bot and Client

!!! danger
    This documentation is a _Work in Progress_ and only meant to be used with the current [rework version](https://github.com/Fluxer-py/fluxer.py/tree/rework) of Fluxer.py, if you are not sure you're using it, you're probably using the stable 0.4.2 version and this docs might not work for  you.

## Bot

Use `fluxer.Bot` (the same class as `fluxer.ext.commands.Bot`) if you need
decorator-based commands, built-in command parsing, groups, converters, checks,
cogs, cooldowns, or the built-in help command.

## Client

Use `fluxer.Client` if you need full event-driven control, custom command
handling, direct REST helpers, cache access, gateway waiters, or advanced
application behavior.

Both start and stop the same way; see [Running your bot](../guide/running.md).
