"""Error types and process exit codes used by qrun."""

from __future__ import annotations

from pathlib import Path


EXIT_OK = 0
EXIT_CLI_ERROR = 64
EXIT_CONFIG_ERROR = 65
EXIT_OUTPUT_ERROR = 73


class QrunError(Exception):
    """A user-facing failure with a stable exit code and location."""

    error_name = "E_CONFIG"
    exit_code = EXIT_CONFIG_ERROR

    def __init__(
        self,
        message: str,
        *,
        file: Path | str | None = None,
        table: str | None = None,
        field: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.file = Path(file).resolve(strict=False) if file is not None else None
        self.table = table
        self.field = field

    def __str__(self) -> str:
        locations: list[str] = []
        if self.file is not None:
            locations.append(f"file={self.file}")
        if self.table is not None:
            locations.append(f"table={self.table}")
        if self.field is not None:
            locations.append(f"field={self.field}")
        prefix = f"ERROR[{self.error_name}]"
        if locations:
            return f"{prefix}: {' '.join(locations)}: {self.message}"
        return f"{prefix}: {self.message}"


class CliError(QrunError):
    """Invalid command-line usage."""

    error_name = "E_CLI"
    exit_code = EXIT_CLI_ERROR


class ConfigError(QrunError):
    """Invalid or inconsistent regression configuration."""


class OutputError(QrunError):
    """Failure while planning or publishing generated files."""

    error_name = "E_OUTPUT"
    exit_code = EXIT_OUTPUT_ERROR

