"""Validated immutable models for the VCS generation flow."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from .config_loader import (
        ConfigReference,
        ensure_safe_component,
        normalize_toml_filename,
        split_reference,
    )
    from .errors import ConfigError
except ImportError:  # pragma: no cover - direct script imports
    from config_loader import (
        ConfigReference,
        ensure_safe_component,
        normalize_toml_filename,
        split_reference,
    )
    from errors import ConfigError


MAX_SEED = 2_147_483_647

MODE_FIELDS = {
    "test_list",
    "com_grp_opts",
    "elab_grp_opts",
    "job_grp_opts",
    "cov_grp_opts",
}
CASE_FIELDS = {
    "test_case",
    "wav_opts",
    "sim_grp_opts",
    "sim_opts",
    "count",
    "seed",
}
COMPILE_FIELDS = {
    "pre_hdl_com_opts",
    "pre_hvl_com_opts",
    "hdl_com_opts",
    "hvl_com_opts",
    "post_hdl_com_opts",
    "post_hvl_com_opts",
}
ELAB_FIELDS = {"pre_elab_opts", "elab_opts", "post_elab_opts", "top"}
JOB_FIELDS = {"job_opts"}
COVERAGE_FIELDS = {"cov_opts", "cov_hier"}
SIMULATION_FIELDS = {"pre_sim_opts", "sim_opts", "post_sim_opts", "sim_verb"}
WAVEFORM_FIELDS = {"dump_opts"}


@dataclass(frozen=True)
class RunRequest:
    summary_list: str
    summary_mode: str
    case_id: str
    cli_seed: int | None = None


@dataclass(frozen=True)
class ResolvedMode:
    name: str
    test_list: str
    compile_ref: ConfigReference
    elab_ref: ConfigReference
    job_ref: ConfigReference
    coverage_ref: ConfigReference | None


@dataclass(frozen=True)
class ResolvedCase:
    case_id: str
    test_case: str
    waveform_file: str
    simulation_ref: ConfigReference
    sim_opts: tuple[str, ...]
    count: int
    configured_seed: int | None


@dataclass(frozen=True)
class CompilePolicy:
    pre_hdl_com_opts: tuple[str, ...]
    pre_hvl_com_opts: tuple[str, ...]
    hdl_com_opts: tuple[str, ...]
    hvl_com_opts: tuple[str, ...]
    post_hdl_com_opts: tuple[str, ...]
    post_hvl_com_opts: tuple[str, ...]
    has_hdl_com_opts: bool = True
    has_hvl_com_opts: bool = True


@dataclass(frozen=True)
class ElabPolicy:
    pre_elab_opts: tuple[str, ...]
    elab_opts: tuple[str, ...]
    post_elab_opts: tuple[str, ...]
    tops: tuple[str, ...]


@dataclass(frozen=True)
class JobPolicy:
    job_opts: str


@dataclass(frozen=True)
class CoveragePolicy:
    cov_opts: tuple[str, ...]
    cov_hier: tuple[str, ...]


@dataclass(frozen=True)
class SimulationPolicy:
    pre_sim_opts: tuple[str, ...]
    sim_opts: tuple[str, ...]
    post_sim_opts: tuple[str, ...]
    sim_verb: str | None


@dataclass(frozen=True)
class WaveformPolicy:
    dump_opts: str


@dataclass(frozen=True)
class SeedSpec:
    automatic: bool
    value: int | None
    directory_token: str
    count_token: int | None

    @property
    def vcs_option(self) -> str:
        if self.automatic:
            return "+ntb_random_seed_automatic"
        return f"+ntb_random_seed={self.value}"


@dataclass(frozen=True)
class GenerationPlan:
    request: RunRequest
    mode: ResolvedMode
    case: ResolvedCase
    compile: CompilePolicy
    elab: ElabPolicy
    job: JobPolicy
    coverage: CoveragePolicy | None
    simulation: SimulationPolicy
    waveform: WaveformPolicy
    seeds: tuple[SeedSpec, ...]
    work_path: Path
    regress_path: Path
    compile_check: Path | None
    elab_check: Path
    simulation_check: Path


@dataclass(frozen=True)
class CaseListing:
    case_id: str
    test_case: str


@dataclass(frozen=True)
class ModeListing:
    name: str
    test_list: str
    cases: tuple[CaseListing, ...]


@dataclass(frozen=True)
class SummaryListing:
    name: str
    modes: tuple[ModeListing, ...]


def _location(path: Path, table: str, field: str | None = None) -> dict[str, object]:
    return {"file": path, "table": table, "field": field}


def _check_fields(
    data: Mapping[str, Any], allowed: set[str], *, path: Path, table: str
) -> None:
    for field in data:
        if field not in allowed:
            raise ConfigError(
                "unknown field", file=path, table=table, field=field
            )


def _required_string(
    data: Mapping[str, Any], field: str, *, path: Path, table: str
) -> str:
    if field not in data:
        raise ConfigError("required field is missing", **_location(path, table, field))
    value = data[field]
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(
            "value must be a non-empty string", **_location(path, table, field)
        )
    if "\0" in value:
        raise ConfigError("value contains NUL", **_location(path, table, field))
    return value


def _options(
    data: Mapping[str, Any], field: str, *, path: Path, table: str
) -> tuple[str, ...]:
    value = data.get(field, ())
    if isinstance(value, str):
        items = (value,)
    elif isinstance(value, (list, tuple)) and all(
        isinstance(item, str) for item in value
    ):
        items = tuple(value)
    else:
        raise ConfigError(
            "value must be a string or an array of strings",
            **_location(path, table, field),
        )
    for item in items:
        if any(char in item for char in ("\0", "\r", "\n")):
            raise ConfigError(
                "option must be a single line without NUL",
                **_location(path, table, field),
            )
    return items


def _positive_int(
    data: Mapping[str, Any],
    field: str,
    *,
    path: Path,
    table: str,
    default: int | None = None,
    maximum: int | None = None,
) -> int | None:
    if field not in data:
        return default
    value = data[field]
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(
            "value must be a positive integer", **_location(path, table, field)
        )
    if maximum is not None and value > maximum:
        raise ConfigError(
            f"value must not exceed {maximum}", **_location(path, table, field)
        )
    return value


def parse_mode(name: str, data: Mapping[str, Any], path: Path) -> ResolvedMode:
    ensure_safe_component(name, label="summary mode", file=path, table=name)
    _check_fields(data, MODE_FIELDS, path=path, table=name)
    test_list = ensure_safe_component(
        _required_string(data, "test_list", path=path, table=name),
        label="test list name",
        file=path,
        table=name,
        field="test_list",
    )
    return ResolvedMode(
        name=name,
        test_list=test_list.removesuffix(".toml"),
        compile_ref=split_reference(
            data.get("com_grp_opts"), file=path, table=name, field="com_grp_opts"
        ),
        elab_ref=split_reference(
            data.get("elab_grp_opts"), file=path, table=name, field="elab_grp_opts"
        ),
        job_ref=split_reference(
            data.get("job_grp_opts"), file=path, table=name, field="job_grp_opts"
        ),
        coverage_ref=(
            split_reference(
                data["cov_grp_opts"], file=path, table=name, field="cov_grp_opts"
            )
            if "cov_grp_opts" in data
            else None
        ),
    )


def parse_case(name: str, data: Mapping[str, Any], path: Path) -> ResolvedCase:
    ensure_safe_component(name, label="case id", file=path, table=name)
    _check_fields(data, CASE_FIELDS, path=path, table=name)
    test_case = _required_string(data, "test_case", path=path, table=name)
    if "\r" in test_case or "\n" in test_case:
        raise ConfigError(
            "value must be a single line", **_location(path, name, "test_case")
        )
    waveform_name = _required_string(data, "wav_opts", path=path, table=name)
    count = _positive_int(data, "count", path=path, table=name, default=1)
    seed = _positive_int(
        data, "seed", path=path, table=name, default=None, maximum=MAX_SEED
    )
    assert count is not None
    return ResolvedCase(
        case_id=name,
        test_case=test_case,
        waveform_file=normalize_toml_filename(
            waveform_name, file=path, table=name, field="wav_opts"
        ),
        simulation_ref=split_reference(
            data.get("sim_grp_opts"), file=path, table=name, field="sim_grp_opts"
        ),
        sim_opts=_options(data, "sim_opts", path=path, table=name),
        count=count,
        configured_seed=seed,
    )


def parse_compile_policy(
    data: Mapping[str, Any], path: Path, table: str
) -> CompilePolicy:
    _check_fields(data, COMPILE_FIELDS, path=path, table=table)
    return CompilePolicy(
        pre_hdl_com_opts=_options(data, "pre_hdl_com_opts", path=path, table=table),
        pre_hvl_com_opts=_options(data, "pre_hvl_com_opts", path=path, table=table),
        hdl_com_opts=_options(data, "hdl_com_opts", path=path, table=table),
        hvl_com_opts=_options(data, "hvl_com_opts", path=path, table=table),
        post_hdl_com_opts=_options(data, "post_hdl_com_opts", path=path, table=table),
        post_hvl_com_opts=_options(data, "post_hvl_com_opts", path=path, table=table),
        has_hdl_com_opts="hdl_com_opts" in data,
        has_hvl_com_opts="hvl_com_opts" in data,
    )


def parse_elab_policy(data: Mapping[str, Any], path: Path, table: str) -> ElabPolicy:
    _check_fields(data, ELAB_FIELDS, path=path, table=table)
    tops = _options(data, "top", path=path, table=table)
    if not tops or any(not top.strip() for top in tops):
        raise ConfigError(
            "at least one non-empty top is required",
            **_location(path, table, "top"),
        )
    return ElabPolicy(
        pre_elab_opts=_options(data, "pre_elab_opts", path=path, table=table),
        elab_opts=_options(data, "elab_opts", path=path, table=table),
        post_elab_opts=_options(data, "post_elab_opts", path=path, table=table),
        tops=tops,
    )


def parse_job_policy(data: Mapping[str, Any], path: Path, table: str) -> JobPolicy:
    _check_fields(data, JOB_FIELDS, path=path, table=table)
    return JobPolicy(_required_string(data, "job_opts", path=path, table=table))


def parse_coverage_policy(
    data: Mapping[str, Any], path: Path, table: str
) -> CoveragePolicy:
    _check_fields(data, COVERAGE_FIELDS, path=path, table=table)
    return CoveragePolicy(
        cov_opts=_options(data, "cov_opts", path=path, table=table),
        cov_hier=_options(data, "cov_hier", path=path, table=table),
    )


def parse_simulation_policy(
    data: Mapping[str, Any], path: Path, table: str
) -> SimulationPolicy:
    _check_fields(data, SIMULATION_FIELDS, path=path, table=table)
    sim_verb: str | None = None
    if "sim_verb" in data:
        value = data["sim_verb"]
        if (
            not isinstance(value, str)
            or not value.strip()
            or any(char in value for char in ("\0", "\r", "\n"))
        ):
            raise ConfigError(
                "value must be a non-empty single-line string",
                **_location(path, table, "sim_verb"),
            )
        sim_verb = value
    return SimulationPolicy(
        pre_sim_opts=_options(data, "pre_sim_opts", path=path, table=table),
        sim_opts=_options(data, "sim_opts", path=path, table=table),
        post_sim_opts=_options(data, "post_sim_opts", path=path, table=table),
        sim_verb=sim_verb,
    )


def parse_waveform_policy(data: Mapping[str, Any], path: Path) -> WaveformPolicy:
    table = "<root>"
    _check_fields(data, WAVEFORM_FIELDS, path=path, table=table)
    dump_opts = _required_string(data, "dump_opts", path=path, table=table)
    return WaveformPolicy(dump_opts)


def expand_seed_specs(case: ResolvedCase, cli_seed: int | None) -> tuple[SeedSpec, ...]:
    """Apply seed priority and count semantics without generating random numbers."""
    if cli_seed is not None:
        if isinstance(cli_seed, bool) or not isinstance(cli_seed, int):
            raise ConfigError("CLI seed must be an integer")
        if not 1 <= cli_seed <= MAX_SEED:
            raise ConfigError(f"CLI seed must be in 1..{MAX_SEED}")

    if case.count > 1:
        return tuple(
            SeedSpec(True, None, "randseed", count_token)
            for count_token in range(case.count)
        )

    selected = cli_seed if cli_seed is not None else case.configured_seed
    if selected is None:
        return (SeedSpec(True, None, "randseed", None),)
    return (SeedSpec(False, selected, str(selected), None),)
