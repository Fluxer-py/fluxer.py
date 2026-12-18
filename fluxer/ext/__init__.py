"""Optional extensions that build on the core client.

`fluxer.ext.commands` adds a prefix-command framework and `fluxer.ext.tasks` adds
background loops.
"""

from . import commands, tasks

__all__ = ("commands", "tasks")
