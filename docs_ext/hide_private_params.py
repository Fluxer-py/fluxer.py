"""Griffe extension that hides private parameters from rendered signatures.

Dataclass models carry back-references such as ``_http`` as init fields. They
are implementation details, so the API reference drops every parameter whose
name starts with an underscore.
"""

from __future__ import annotations

from typing import Any

import griffe


class HidePrivateParams(griffe.Extension):
    """Remove ``_``-prefixed parameters from functions and dataclass inits."""

    def on_package(self, *, pkg: griffe.Module, **kwargs: Any) -> None:
        """Strip private parameters once the whole package is loaded."""
        self._walk(pkg, set())

    def _walk(self, obj: griffe.Object, seen: set[str]) -> None:
        if obj.path in seen:
            return
        seen.add(obj.path)
        for member in obj.members.values():
            if member.is_alias:
                continue
            if isinstance(member, griffe.Function):
                self._strip(member)
            elif isinstance(member, (griffe.Class, griffe.Module)):
                self._walk(member, seen)

    @staticmethod
    def _strip(func: griffe.Function) -> None:
        params = [p for p in func.parameters if not p.name.startswith("_")]
        if len(params) != len(func.parameters):
            func.parameters = griffe.Parameters(*params)
