"""Re-exports `Cog` from `fluxer.ext.commands` so it can be imported as `fluxer.Cog`."""

from .ext.commands.cog import Cog

__all__ = ("Cog",)
