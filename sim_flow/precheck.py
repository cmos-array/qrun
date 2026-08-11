#!/usr/bin/env python3
"""Validate the simulation environment and regression TOML syntax."""

from __future__ import annotations

import os
import sys
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path


REQUIRED_ENV_VARS: tuple[str, ...] = (
    "PROJ_PATH",
    "WORK_PATH",
    "HDL_TOP_PATH",
    "HVL_TOP_PATH",
    "UVM_HOME",
    "VERDI_HOME",
    "NOVAS_HOME",
)

EXIT_ENVIRONMENT_ERROR = 2
EXIT_DISCOVERY_ERROR = 3
EXIT_TOML_ERROR = 4


class PrecheckError(Exception):
    """A precheck failure that maps to a process exit code."""

    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def validate_environment(environ: Mapping[str, str]) -> dict[str, str]:
    """Return required environment values or report all missing entries."""
    missing = [name for name in REQUIRED_ENV_VARS if not environ.get(name, "").strip()]
    if missing:
        raise PrecheckError(
            f"missing required environment variables: {', '.join(missing)}",
            EXIT_ENVIRONMENT_ERROR,
        )

    return {name: environ[name] for name in REQUIRED_ENV_VARS}


def discover_toml_files(regress_dir: Path) -> list[Path]:
    """Return all regression TOML files in a stable order."""
    display_path = regress_dir.resolve(strict=False)
    if not regress_dir.exists():
        raise PrecheckError(
            f"regression configuration directory does not exist: {display_path}",
            EXIT_DISCOVERY_ERROR,
        )
    if not regress_dir.is_dir():
        raise PrecheckError(
            f"regression configuration path is not a directory: {display_path}",
            EXIT_DISCOVERY_ERROR,
        )

    try:
        paths = sorted(
            (path for path in regress_dir.rglob("*.toml") if path.is_file()),
            key=lambda path: str(path),
        )
    except OSError as exc:
        raise PrecheckError(
            f"cannot scan regression configuration directory {display_path}: {exc}",
            EXIT_DISCOVERY_ERROR,
        ) from exc

    if not paths:
        raise PrecheckError(
            f"no TOML files found under regression configuration directory: {display_path}",
            EXIT_DISCOVERY_ERROR,
        )

    return paths


def validate_toml_files(paths: Sequence[Path]) -> list[str]:
    """Parse every TOML file and return all syntax or read errors."""
    errors: list[str] = []

    for path in paths:
        display_path = path.resolve(strict=False)
        try:
            with path.open("rb") as stream:
                tomllib.load(stream)
        except tomllib.TOMLDecodeError as exc:
            errors.append(f"invalid TOML file {display_path}: {exc}")
        except OSError as exc:
            errors.append(f"cannot read TOML file {display_path}: {exc}")

    return errors


def main() -> int:
    try:
        environment = validate_environment(os.environ)
        regress_dir = Path(environment["HVL_TOP_PATH"]) / "regress"
        toml_files = discover_toml_files(regress_dir)
    except PrecheckError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code

    errors = validate_toml_files(toml_files)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(
            f"ERROR: TOML validation failed for {len(errors)} of "
            f"{len(toml_files)} file(s).",
            file=sys.stderr,
        )
        return EXIT_TOML_ERROR

    print(
        f"Precheck passed: validated {len(toml_files)} TOML file(s) under "
        f"{regress_dir.resolve(strict=False)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
