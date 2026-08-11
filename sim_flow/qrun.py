#!/usr/bin/env python3
"""Command-line entry point for validated VCS flow generation."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import NoReturn, Sequence

if __package__ in {None, ""}:  # Support ``python sim_flow/qrun.py``.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from config_model import MAX_SEED, RunRequest
    from errors import CliError, OutputError, QrunError
    from generator import generate
    from validator import FlowValidator, render_listings
else:  # pragma: no cover - exercised through package imports
    from .config_model import MAX_SEED, RunRequest
    from .errors import CliError, OutputError, QrunError
    from .generator import generate
    from .validator import FlowValidator, render_listings


class _HelpRequested(Exception):
    pass


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise CliError(message)

    def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
        if status == 0:
            raise _HelpRequested
        raise CliError((message or "invalid command-line usage").strip())


def _component(value: str) -> str:
    if not value or value != value.strip():
        raise argparse.ArgumentTypeError(
            "name must be non-empty and have no surrounding whitespace"
        )
    if value in {".", ".."} or any(
        char in value for char in ("/", "\\", "\0", "\r", "\n")
    ):
        raise argparse.ArgumentTypeError(f"unsafe name: {value!r}")
    return value


def _summary_component(value: str) -> str:
    name = value.removesuffix(".toml")
    return _component(name)


def _seed(value: str) -> int:
    try:
        parsed = int(value, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("seed must be an integer") from exc
    if not 1 <= parsed <= MAX_SEED:
        raise argparse.ArgumentTypeError(f"seed must be in 1..{MAX_SEED}")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="qrun.py",
        description="Validate regression TOML and generate a VCS simulation flow.",
    )
    parser.add_argument("-sl", "--summary-list", type=_summary_component)
    parser.add_argument("-sm", "--summary-mode", type=_component)
    parser.add_argument("-ci", "--case-id", type=_component)
    parser.add_argument("-seed", "--seed", type=_seed)
    parser.add_argument(
        "-s", "--show", action="store_true", help="show validated configurations"
    )
    return parser


def parse_cli(argv: Sequence[str] | None = None) -> argparse.Namespace:
    args = build_parser().parse_args(argv)
    if args.show:
        if args.summary_mode is not None and args.summary_list is None:
            raise CliError("--summary-mode requires --summary-list in show mode")
        if args.case_id is not None or args.seed is not None:
            raise CliError("--show cannot be combined with --case-id or --seed")
    else:
        missing = [
            option
            for option, value in (
                ("--summary-list", args.summary_list),
                ("--summary-mode", args.summary_mode),
                ("--case-id", args.case_id),
            )
            if value is None
        ]
        if missing:
            raise CliError(
                f"normal generation requires {', '.join(missing)}"
            )
    return args


def run_precheck() -> int:
    """Execute precheck.py as a real subprocess using this interpreter."""
    precheck_path = Path(__file__).resolve().parent / "precheck.py"
    try:
        completed = subprocess.run(
            [sys.executable, str(precheck_path)], check=False
        )
    except OSError as exc:
        raise OutputError(f"cannot execute precheck: {exc}", file=precheck_path) from exc
    return completed.returncode


def _seed_summary(plan: object) -> str:
    seeds = getattr(plan, "seeds")
    return ",".join(
        "automatic" if seed.automatic else str(seed.value) for seed in seeds
    )


def main(argv: Sequence[str] | None = None) -> int:
    try:
        precheck_exit = run_precheck()
        if precheck_exit != 0:
            return precheck_exit

        try:
            args = parse_cli(argv)
        except _HelpRequested:
            return 0

        regress_path = Path(os.environ["HVL_TOP_PATH"]) / "regress"
        validator = FlowValidator(regress_path)
        if args.show:
            listings = validator.build_listings(args.summary_list, args.summary_mode)
            sys.stdout.write(render_listings(listings))
            return 0

        request = RunRequest(
            args.summary_list, args.summary_mode, args.case_id, args.seed
        )
        plan = validator.build_plan(request, Path(os.environ["WORK_PATH"]))
        if plan.case.count > 1 and (
            plan.request.cli_seed is not None or plan.case.configured_seed is not None
        ):
            print(
                "WARNING: explicit seed ignored because count > 1; "
                "VCS automatic random seeds will be used.",
                file=sys.stderr,
            )
        result = generate(plan)
        print(f"Generated VCS flow: {result.mode_dir}")
        print(
            f"case={plan.case.case_id} test_case={plan.case.test_case} "
            f"seeds={_seed_summary(plan)} files={len(result.files)}"
        )
        return 0
    except _HelpRequested:
        return 0
    except QrunError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except KeyError as exc:
        error = OutputError(f"required environment variable disappeared: {exc.args[0]}")
        print(str(error), file=sys.stderr)
        return error.exit_code


if __name__ == "__main__":
    sys.exit(main())
