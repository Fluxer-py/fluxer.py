"""Check that every public class and function has an API reference entry.

Run from the ``fluxer.py`` folder::

    uv run python docs_ext/check_api_coverage.py

It loads the package with griffe, the loader mkdocstrings uses, collects every
public module-level class and function (by the module that defines it), and
compares them with the ``::: path`` entries under ``docs/api``. Aliases such as
``fluxer.Channel`` resolve to their definition, so one entry covers every name
an object is exported under. Exits with status 1 and lists the gaps when an
object has no entry.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import griffe

ROOT = Path(__file__).resolve().parent.parent
API_DIR = ROOT / "docs" / "api"

# Modules that hold only internals: the gateway connection, the cache and
# the command-string parser. Nothing in them is meant to be used directly.
INTERNAL_MODULES = {
    "fluxer.gateway",
    "fluxer.state",
    "fluxer.ext.commands.view",
}

# Public-looking names that are deliberately left out of the reference.
IGNORED = {
    # Internal helpers called by the library itself.
    "fluxer.events.fluxer_event_from_dispatch",
    "fluxer.errors.http_exception_from_status",
    "fluxer.fluxer_models.parse_search_response",
    "fluxer.utils.process_embed_args",
    "fluxer._logging.stream_supports_colour",
    # One gateway session of an AutoShardedClient; users get ShardInfo instead.
    "fluxer.shard.Shard",
}


def _is_public_module(module: griffe.Module) -> bool:
    parts = module.path.split(".")
    return not any(part.startswith("_") for part in parts[1:])


def _public_objects(package: griffe.Module) -> set[str]:
    found: set[str] = set()
    stack = [package]
    while stack:
        module = stack.pop()
        if not _is_public_module(module) or module.path in INTERNAL_MODULES:
            continue
        for name, member in module.members.items():
            if member.is_alias:
                continue
            if isinstance(member, griffe.Module):
                stack.append(member)
            elif name.startswith("_"):
                continue
            elif isinstance(member, (griffe.Class, griffe.Function)):
                found.add(member.path)
    return found - IGNORED


def _documented(package: griffe.Module) -> tuple[set[str], list[str]]:
    documented: set[str] = set()
    unresolved: list[str] = []
    for page in sorted(API_DIR.rglob("*.md")):
        for path in re.findall(r"^::: (\S+)", page.read_text("utf-8"), re.MULTILINE):
            try:
                obj = package.modules_collection.get_member(path)
                documented.add(obj.final_target.path if obj.is_alias else obj.path)
            except (KeyError, griffe.AliasResolutionError, griffe.CyclicAliasError):
                unresolved.append(f"{page.relative_to(ROOT)}: {path}")
    return documented, unresolved


def main() -> int:
    """Print reference gaps and return the exit status."""
    extensions = griffe.load_extensions(
        "dataclasses", str(ROOT / "docs_ext" / "hide_private_params.py")
    )
    package = griffe.load(
        "fluxer",
        search_paths=[str(ROOT)],
        extensions=extensions,
        resolve_aliases=True,
    )
    assert isinstance(package, griffe.Module)
    public = _public_objects(package)
    documented, unresolved = _documented(package)
    missing = sorted(public - documented)

    for line in unresolved:
        print(f"unresolved ::: entry  {line}")
    for path in missing:
        print(f"missing from docs/api  {path}")
    total = len(public)
    print(f"{total - len(missing)}/{total} public objects documented")
    return 1 if missing or unresolved else 0


if __name__ == "__main__":
    sys.exit(main())
