---
icon: lucide/shield-check
---

# Checks

Decorators that decide whether a command may run. A failing check raises a [`CheckFailure`][fluxer.ext.commands.CheckFailure] subclass.

See also: [Checks](../../../ext/commands/checks.md) in the guide.

::: fluxer.ext.commands.check

::: fluxer.ext.commands.check_any

::: fluxer.ext.commands.has_role

::: fluxer.ext.commands.has_any_role

::: fluxer.ext.commands.has_permissions

::: fluxer.ext.commands.has_guild_permissions

::: fluxer.ext.commands.bot_has_role

::: fluxer.ext.commands.bot_has_any_role

::: fluxer.ext.commands.bot_has_permissions

::: fluxer.ext.commands.bot_has_guild_permissions

::: fluxer.ext.commands.dm_only

::: fluxer.ext.commands.guild_only

::: fluxer.ext.commands.is_nsfw

::: fluxer.ext.commands.is_owner

## Shortcuts in `fluxer`

`fluxer.has_role` and `fluxer.has_permission` are thin wrappers kept from earlier
fluxer.py versions. Prefer the `commands` checks above.

::: fluxer.checks.has_role

::: fluxer.checks.has_permission
