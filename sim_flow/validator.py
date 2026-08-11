"""Dependency-graph validation and generation-plan construction."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, TypeVar

try:
    from .config_loader import ConfigLoader, ConfigReference, ensure_safe_component
    from .config_model import (
        CaseListing,
        CompilePolicy,
        CoveragePolicy,
        ElabPolicy,
        GenerationPlan,
        JobPolicy,
        ModeListing,
        ResolvedCase,
        ResolvedMode,
        RunRequest,
        SimulationPolicy,
        SummaryListing,
        expand_seed_specs,
        parse_case,
        parse_compile_policy,
        parse_coverage_policy,
        parse_elab_policy,
        parse_job_policy,
        parse_mode,
        parse_simulation_policy,
        parse_waveform_policy,
        WaveformPolicy,
    )
    from .errors import ConfigError, OutputError
    from .inheritance import resolve_inheritance
except ImportError:  # pragma: no cover - direct script imports
    from config_loader import ConfigLoader, ConfigReference, ensure_safe_component
    from config_model import (
        CaseListing,
        CompilePolicy,
        CoveragePolicy,
        ElabPolicy,
        GenerationPlan,
        JobPolicy,
        ModeListing,
        ResolvedCase,
        ResolvedMode,
        RunRequest,
        SimulationPolicy,
        SummaryListing,
        expand_seed_specs,
        parse_case,
        parse_compile_policy,
        parse_coverage_policy,
        parse_elab_policy,
        parse_job_policy,
        parse_mode,
        parse_simulation_policy,
        parse_waveform_policy,
        WaveformPolicy,
    )
    from errors import ConfigError, OutputError
    from inheritance import resolve_inheritance


T = TypeVar("T")


class FlowValidator:
    """Resolve and validate every dependency needed by a selected flow."""

    def __init__(self, regress_path: Path) -> None:
        self.regress_path = regress_path.resolve(strict=False)
        self.loader = ConfigLoader(self.regress_path)
        self._resolved_cache: dict[Path, dict[str, dict[str, Any]]] = {}

    def _resolved_tables(
        self,
        path: Path,
        *,
        source_file: Path | None = None,
        source_table: str | None = None,
        source_field: str | None = None,
    ) -> dict[str, dict[str, Any]]:
        resolved_path = path.resolve(strict=False)
        if resolved_path not in self._resolved_cache:
            tables = self.loader.load_tables(
                path,
                source_file=source_file,
                source_table=source_table,
                source_field=source_field,
            )
            self._resolved_cache[resolved_path] = resolve_inheritance(tables, resolved_path)
        return self._resolved_cache[resolved_path]

    @staticmethod
    def _select_table(
        tables: Mapping[str, Mapping[str, Any]],
        selected: str,
        *,
        target_path: Path,
        source_path: Path | None = None,
        source_table: str | None = None,
        source_field: str | None = None,
    ) -> Mapping[str, Any]:
        if selected not in tables:
            message = f"referenced table {selected!r} does not exist in {target_path.resolve(strict=False)}"
            raise ConfigError(
                message,
                file=source_path or target_path,
                table=source_table or selected,
                field=source_field,
            )
        return tables[selected]

    def _parse_all(
        self,
        tables: Mapping[str, Mapping[str, Any]],
        path: Path,
        parser: Callable[[str, Mapping[str, Any], Path], T],
    ) -> dict[str, T]:
        return {name: parser(name, tables[name], path) for name in sorted(tables)}

    def _load_policy(
        self,
        category: str,
        reference: ConfigReference,
        parser: Callable[[Mapping[str, Any], Path, str], T],
        *,
        source_path: Path,
        source_table: str,
        source_field: str,
    ) -> T:
        path = self.loader.path(category, reference.filename)
        tables = self._resolved_tables(
            path,
            source_file=source_path,
            source_table=source_table,
            source_field=source_field,
        )
        # All tables in a participating policy file must satisfy its schema.
        parsed = {name: parser(value, path, name) for name, value in tables.items()}
        self._select_table(
            tables,
            reference.table,
            target_path=path,
            source_path=source_path,
            source_table=source_table,
            source_field=source_field,
        )
        return parsed[reference.table]

    def _load_waveform(
        self, case: ResolvedCase, *, case_path: Path
    ) -> tuple[WaveformPolicy, Path]:
        path = self.loader.path("run", case.waveform_file)
        document = self.loader.load(
            path,
            source_file=case_path,
            source_table=case.case_id,
            source_field="wav_opts",
        )
        return parse_waveform_policy(document, path), path

    def _mode_policies(
        self, mode: ResolvedMode, *, summary_path: Path
    ) -> tuple[CompilePolicy, ElabPolicy, JobPolicy, CoveragePolicy | None]:
        compile_policy = self._load_policy(
            "build",
            mode.compile_ref,
            parse_compile_policy,
            source_path=summary_path,
            source_table=mode.name,
            source_field="com_grp_opts",
        )
        elab_policy = self._load_policy(
            "build",
            mode.elab_ref,
            parse_elab_policy,
            source_path=summary_path,
            source_table=mode.name,
            source_field="elab_grp_opts",
        )
        job_policy = self._load_policy(
            "preparation",
            mode.job_ref,
            parse_job_policy,
            source_path=summary_path,
            source_table=mode.name,
            source_field="job_grp_opts",
        )
        coverage_policy = None
        if mode.coverage_ref is not None:
            coverage_policy = self._load_policy(
                "build",
                mode.coverage_ref,
                parse_coverage_policy,
                source_path=summary_path,
                source_table=mode.name,
                source_field="cov_grp_opts",
            )
        return compile_policy, elab_policy, job_policy, coverage_policy

    def _case_policies(
        self, case: ResolvedCase, *, case_path: Path
    ) -> tuple[SimulationPolicy, WaveformPolicy]:
        simulation = self._load_policy(
            "run",
            case.simulation_ref,
            parse_simulation_policy,
            source_path=case_path,
            source_table=case.case_id,
            source_field="sim_grp_opts",
        )
        waveform, _ = self._load_waveform(case, case_path=case_path)
        return simulation, waveform

    def _check_rule_paths(
        self, *, compile_enabled: bool
    ) -> tuple[Path | None, Path, Path]:
        compile_path = (
            self.loader.path("build", "default.com.chk.toml")
            if compile_enabled
            else None
        )
        elab_path = self.loader.path("build", "default.elab.chk.toml")
        simulation_path = self.loader.path("build", "default.sim.chk.toml")
        for path in (compile_path, elab_path, simulation_path):
            if path is None:
                continue
            self.loader.load(path)
        return compile_path, elab_path, simulation_path

    @staticmethod
    def _validate_work_path(work_path: Path) -> Path:
        resolved = work_path.resolve(strict=False)
        if not work_path.exists():
            raise OutputError("WORK_PATH does not exist", file=resolved)
        if not work_path.is_dir():
            raise OutputError("WORK_PATH is not a directory", file=resolved)
        if not os.access(resolved, os.W_OK):
            raise OutputError("WORK_PATH is not writable", file=resolved)
        return resolved

    def build_plan(self, request: RunRequest, work_path: Path) -> GenerationPlan:
        summary_name = ensure_safe_component(
            request.summary_list.removesuffix(".toml"), label="summary list"
        )
        mode_name = ensure_safe_component(request.summary_mode, label="summary mode")
        case_id = ensure_safe_component(request.case_id, label="case id")
        summary_path = self.loader.path("summary_list", f"{summary_name}.toml")
        summary_tables = self._resolved_tables(summary_path)
        modes = self._parse_all(summary_tables, summary_path, parse_mode)
        if mode_name not in modes:
            raise ConfigError(
                f"summary mode {mode_name!r} does not exist",
                file=summary_path,
                table=mode_name,
            )
        mode = modes[mode_name]

        test_list_path = self.loader.path("test_list", f"{mode.test_list}.toml")
        case_tables = self._resolved_tables(
            test_list_path,
            source_file=summary_path,
            source_table=mode.name,
            source_field="test_list",
        )
        cases = self._parse_all(case_tables, test_list_path, parse_case)
        if case_id not in cases:
            raise ConfigError(
                f"case id {case_id!r} does not exist",
                file=test_list_path,
                table=case_id,
            )
        case = cases[case_id]

        compile_policy, elab_policy, job_policy, coverage_policy = self._mode_policies(
            mode, summary_path=summary_path
        )
        simulation_policy, waveform_policy = self._case_policies(
            case, case_path=test_list_path
        )
        check_paths = self._check_rule_paths(
            compile_enabled=(
                compile_policy.has_hdl_com_opts
                or compile_policy.has_hvl_com_opts
            )
        )
        validated_work_path = self._validate_work_path(work_path)
        seeds = expand_seed_specs(case, request.cli_seed)

        normalized_request = RunRequest(summary_name, mode_name, case_id, request.cli_seed)
        return GenerationPlan(
            request=normalized_request,
            mode=mode,
            case=case,
            compile=compile_policy,
            elab=elab_policy,
            job=job_policy,
            coverage=coverage_policy,
            simulation=simulation_policy,
            waveform=waveform_policy,
            seeds=seeds,
            work_path=validated_work_path,
            regress_path=self.regress_path,
            compile_check=check_paths[0],
            elab_check=check_paths[1],
            simulation_check=check_paths[2],
        )

    def build_listings(
        self, summary_list: str | None = None, summary_mode: str | None = None
    ) -> tuple[SummaryListing, ...]:
        """Validate the requested show scope and return sorted display data."""
        if summary_mode is not None and summary_list is None:
            raise ConfigError("summary mode requires a summary list")
        if summary_list is not None:
            summary_name = ensure_safe_component(
                summary_list.removesuffix(".toml"), label="summary list"
            )
            summary_paths = [
                self.loader.path("summary_list", f"{summary_name}.toml")
            ]
        else:
            summary_paths = self.loader.summary_paths()

        listings: list[SummaryListing] = []
        for summary_path in summary_paths:
            tables = self._resolved_tables(summary_path)
            if summary_mode is not None:
                selected_mode = ensure_safe_component(summary_mode, label="summary mode")
                if selected_mode not in tables:
                    raise ConfigError(
                        f"summary mode {selected_mode!r} does not exist",
                        file=summary_path,
                        table=selected_mode,
                    )
                mode_names = [selected_mode]
            else:
                mode_names = sorted(tables)

            mode_listings: list[ModeListing] = []
            for mode_name in mode_names:
                mode = parse_mode(mode_name, tables[mode_name], summary_path)
                self._mode_policies(mode, summary_path=summary_path)
                test_list_path = self.loader.path(
                    "test_list", f"{mode.test_list}.toml"
                )
                case_tables = self._resolved_tables(
                    test_list_path,
                    source_file=summary_path,
                    source_table=mode.name,
                    source_field="test_list",
                )
                cases = self._parse_all(case_tables, test_list_path, parse_case)
                case_listings: list[CaseListing] = []
                for case_id in sorted(cases):
                    case = cases[case_id]
                    self._case_policies(case, case_path=test_list_path)
                    case_listings.append(CaseListing(case.case_id, case.test_case))
                mode_listings.append(
                    ModeListing(mode.name, mode.test_list, tuple(case_listings))
                )
            listings.append(
                SummaryListing(summary_path.stem, tuple(mode_listings))
            )
        return tuple(sorted(listings, key=lambda item: item.name))


def truncated(items: Sequence[T]) -> list[T | str]:
    """Apply the per-group 20-item display rule."""
    if len(items) <= 20:
        return list(items)
    omitted = len(items) - 20
    return [*items[:10], f"... omitted {omitted} item(s) ...", *items[-10:]]


def render_listings(listings: Sequence[SummaryListing]) -> str:
    """Render validated show data without touching the output directory."""
    lines: list[str] = []
    for summary_entry in truncated(listings):
        if isinstance(summary_entry, str):
            lines.append(summary_entry)
            continue
        lines.append(summary_entry.name)
        for mode_entry in truncated(summary_entry.modes):
            if isinstance(mode_entry, str):
                lines.append(f"  {mode_entry}")
                continue
            lines.append(
                f"  {mode_entry.name} -> test_list: {mode_entry.test_list}"
            )
            for case_entry in truncated(mode_entry.cases):
                if isinstance(case_entry, str):
                    lines.append(f"    {case_entry}")
                else:
                    lines.append(
                        f"    {case_entry.case_id} -> test_case: {case_entry.test_case}"
                    )
    return "\n".join(lines) + ("\n" if lines else "")
