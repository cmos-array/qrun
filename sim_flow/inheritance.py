"""Resolve same-file TOML table inheritance."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:
    from .errors import ConfigError
except ImportError:  # pragma: no cover - direct script imports
    from errors import ConfigError


MAX_INHERITANCE_DEPTH = 10

OPTION_FIELDS = {
    "pre_hdl_com_opts",
    "pre_hvl_com_opts",
    "hdl_com_opts",
    "hvl_com_opts",
    "post_hdl_com_opts",
    "post_hvl_com_opts",
    "pre_elab_opts",
    "elab_opts",
    "post_elab_opts",
    "cov_opts",
    "cov_hier",
    "pre_sim_opts",
    "sim_opts",
    "post_sim_opts",
}
MULTILINE_FIELDS = {"job_opts", "dump_opts"}
LIST_FIELDS = {"top"}
STRING_FIELDS = {
    "test_list",
    "com_grp_opts",
    "elab_grp_opts",
    "job_grp_opts",
    "cov_grp_opts",
    "test_case",
    "wav_opts",
    "sim_grp_opts",
    "sim_verb",
}
INTEGER_FIELDS = {"count", "seed"}


def _string_or_list(value: object, *, path: Path, table: str, field: str) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise ConfigError(
        "inherited option must be a string or an array of strings",
        file=path,
        table=table,
        field=field,
    )


def _join_multiline(parent: str, child: str) -> str:
    if not parent:
        return child
    if not child:
        return parent
    return parent.rstrip("\r\n") + "\n" + child.lstrip("\r\n")


def merge_tables(
    parent: Mapping[str, Any],
    child: Mapping[str, Any],
    *,
    path: Path,
    table: str,
) -> dict[str, Any]:
    """Merge one resolved parent into a child without mutating either input."""
    result = copy.deepcopy(dict(parent))
    for field, child_value in child.items():
        if field == "extends":
            continue
        if field not in result:
            result[field] = copy.deepcopy(child_value)
            continue

        parent_value = result[field]
        if field in OPTION_FIELDS or field in LIST_FIELDS:
            result[field] = _string_or_list(
                parent_value, path=path, table=table, field=field
            ) + _string_or_list(child_value, path=path, table=table, field=field)
        elif field in MULTILINE_FIELDS:
            if not isinstance(parent_value, str) or not isinstance(child_value, str):
                raise ConfigError(
                    "inherited multiline value must be a string",
                    file=path,
                    table=table,
                    field=field,
                )
            result[field] = _join_multiline(parent_value, child_value)
        elif field in STRING_FIELDS:
            if not isinstance(parent_value, str) or not isinstance(child_value, str):
                raise ConfigError(
                    "inherited scalar value must be a string",
                    file=path,
                    table=table,
                    field=field,
                )
            result[field] = child_value
        elif field in INTEGER_FIELDS:
            if (
                isinstance(parent_value, bool)
                or not isinstance(parent_value, int)
                or isinstance(child_value, bool)
                or not isinstance(child_value, int)
            ):
                raise ConfigError(
                    "inherited scalar value must be an integer",
                    file=path,
                    table=table,
                    field=field,
                )
            result[field] = child_value
        else:
            if type(parent_value) is not type(child_value):
                raise ConfigError(
                    "inherited field has incompatible parent and child types",
                    file=path,
                    table=table,
                    field=field,
                )
            result[field] = copy.deepcopy(child_value)
    return result


def resolve_inheritance(
    tables: Mapping[str, Mapping[str, Any]],
    path: Path,
    *,
    max_depth: int = MAX_INHERITANCE_DEPTH,
) -> dict[str, dict[str, Any]]:
    """Resolve every table with three-color DFS and a depth-aware memo."""
    source: dict[str, dict[str, Any]] = {}
    for name, value in tables.items():
        if not isinstance(value, Mapping):
            raise ConfigError("table value must be a mapping", file=path, table=name)
        source[name] = copy.deepcopy(dict(value))

    state: dict[str, int] = {name: 0 for name in source}
    resolved: dict[str, dict[str, Any]] = {}
    lineages: dict[str, tuple[str, ...]] = {}

    def visit(name: str, stack: tuple[str, ...]) -> dict[str, Any]:
        if state[name] == 2:
            return resolved[name]
        if state[name] == 1:
            start = stack.index(name) if name in stack else 0
            cycle = stack[start:] + (name,)
            raise ConfigError(
                f"inheritance cycle: {' -> '.join(cycle)}", file=path, table=name
            )

        state[name] = 1
        current = source[name]
        parent_name = current.get("extends")
        if parent_name is None:
            value = merge_tables({}, current, path=path, table=name)
            lineage = (name,)
        else:
            if not isinstance(parent_name, str) or not parent_name.strip():
                raise ConfigError(
                    "extends must be a non-empty string",
                    file=path,
                    table=name,
                    field="extends",
                )
            if parent_name not in source:
                chain = stack + (name, parent_name)
                raise ConfigError(
                    f"parent table {parent_name!r} does not exist; chain: "
                    f"{' -> '.join(chain)}",
                    file=path,
                    table=name,
                    field="extends",
                )
            next_chain = stack + (name, parent_name)
            if len(next_chain) - 1 > max_depth:
                raise ConfigError(
                    f"inheritance depth exceeds {max_depth}; start={next_chain[0]} "
                    f"depth={len(next_chain) - 1} chain: {' -> '.join(next_chain)}",
                    file=path,
                    table=next_chain[0],
                    field="extends",
                )
            parent = visit(parent_name, stack + (name,))
            lineage = (name,) + lineages[parent_name]
            depth = len(lineage) - 1
            if depth > max_depth:
                raise ConfigError(
                    f"inheritance depth exceeds {max_depth}; start={name} "
                    f"depth={depth} chain: {' -> '.join(lineage)}",
                    file=path,
                    table=name,
                    field="extends",
                )
            value = merge_tables(parent, current, path=path, table=name)

        state[name] = 2
        resolved[name] = value
        lineages[name] = lineage
        return value

    for table_name in source:
        visit(table_name, ())
    return copy.deepcopy(resolved)
