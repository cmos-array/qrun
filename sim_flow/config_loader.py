"""TOML loading, caching, and configuration-reference helpers."""

from __future__ import annotations

import copy
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from .errors import ConfigError
except ImportError:  # pragma: no cover - direct script imports
    from errors import ConfigError


@dataclass(frozen=True)
class ConfigReference:
    """A validated ``file::table`` reference."""

    filename: str
    table: str


def ensure_safe_component(
    value: str,
    *,
    label: str,
    file: Path | None = None,
    table: str | None = None,
    field: str | None = None,
) -> str:
    """Validate a value that will participate in a generated path."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise ConfigError(
            f"{label} must be a non-empty string without surrounding whitespace",
            file=file,
            table=table,
            field=field,
        )
    if value in {".", ".."} or any(
        char in value for char in ("/", "\\", "\0", "\r", "\n")
    ):
        raise ConfigError(
            f"unsafe {label} {value!r}", file=file, table=table, field=field
        )
    return value


def normalize_toml_filename(
    value: str,
    *,
    file: Path | None = None,
    table: str | None = None,
    field: str | None = None,
) -> str:
    """Return a safe TOML filename, adding the suffix when needed."""
    name = ensure_safe_component(
        value, label="configuration filename", file=file, table=table, field=field
    )
    if not name.endswith(".toml"):
        name += ".toml"
    return name


def split_reference(
    value: object,
    *,
    file: Path,
    table: str,
    field: str,
) -> ConfigReference:
    """Parse and validate a reference of the form ``file::table``."""
    if not isinstance(value, str):
        raise ConfigError(
            "reference must be a string in 'file::table' form",
            file=file,
            table=table,
            field=field,
        )
    parts = value.split("::")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ConfigError(
            "reference must contain exactly one '::' with non-empty file and table",
            file=file,
            table=table,
            field=field,
        )
    filename = normalize_toml_filename(
        parts[0], file=file, table=table, field=field
    )
    target_table = ensure_safe_component(
        parts[1],
        label="referenced table name",
        file=file,
        table=table,
        field=field,
    )
    return ConfigReference(filename, target_table)


class ConfigLoader:
    """Read TOML files below one regression root with a per-run cache."""

    def __init__(self, regress_root: Path) -> None:
        self.regress_root = regress_root.resolve(strict=False)
        self._cache: dict[Path, dict[str, Any]] = {}

    def path(self, category: str, filename: str) -> Path:
        safe_category = ensure_safe_component(category, label="configuration category")
        safe_name = normalize_toml_filename(filename)
        candidate = (self.regress_root / safe_category / safe_name).resolve(strict=False)
        try:
            candidate.relative_to(self.regress_root)
        except ValueError as exc:
            raise ConfigError(
                "configuration path escapes the regression directory", file=candidate
            ) from exc
        return candidate

    def require_file(
        self,
        path: Path,
        *,
        source_file: Path | None = None,
        source_table: str | None = None,
        source_field: str | None = None,
    ) -> Path:
        display = path.resolve(strict=False)
        if not path.exists():
            raise ConfigError(
                f"referenced file does not exist: {display}",
                file=source_file or display,
                table=source_table,
                field=source_field,
            )
        if not path.is_file():
            raise ConfigError(
                f"referenced path is not a regular file: {display}",
                file=source_file or display,
                table=source_table,
                field=source_field,
            )
        try:
            with path.open("rb"):
                pass
        except OSError as exc:
            raise ConfigError(
                f"referenced file is not readable: {display}: {exc}",
                file=source_file or display,
                table=source_table,
                field=source_field,
            ) from exc
        return display

    def load(
        self,
        path: Path,
        *,
        source_file: Path | None = None,
        source_table: str | None = None,
        source_field: str | None = None,
    ) -> dict[str, Any]:
        """Load one TOML document and return a defensive deep copy."""
        resolved = self.require_file(
            path,
            source_file=source_file,
            source_table=source_table,
            source_field=source_field,
        )
        if resolved not in self._cache:
            try:
                with resolved.open("rb") as stream:
                    document = tomllib.load(stream)
            except (OSError, tomllib.TOMLDecodeError) as exc:
                raise ConfigError(f"cannot load TOML: {exc}", file=resolved) from exc
            self._cache[resolved] = document
        return copy.deepcopy(self._cache[resolved])

    def load_tables(
        self,
        path: Path,
        *,
        source_file: Path | None = None,
        source_table: str | None = None,
        source_field: str | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Load a document whose top-level entries must all be tables."""
        document = self.load(
            path,
            source_file=source_file,
            source_table=source_table,
            source_field=source_field,
        )
        for name, value in document.items():
            if not isinstance(value, Mapping):
                raise ConfigError(
                    "top-level entry must be a table", file=path, table=name
                )
        return {name: dict(value) for name, value in document.items()}

    def summary_paths(self) -> list[Path]:
        directory = self.regress_root / "summary_list"
        if not directory.exists() or not directory.is_dir():
            raise ConfigError(
                "summary_list directory does not exist or is not a directory",
                file=directory,
            )
        try:
            return sorted(
                (path.resolve() for path in directory.glob("*.toml") if path.is_file()),
                key=lambda path: path.name,
            )
        except OSError as exc:
            raise ConfigError(
                f"cannot scan summary_list directory: {exc}", file=directory
            ) from exc
