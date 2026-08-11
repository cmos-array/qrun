"""Pure renderers for VCS Makefiles, command files, and csh scripts."""

from __future__ import annotations

import shlex
from pathlib import Path

try:
    from .config_model import (
        CompilePolicy,
        CoveragePolicy,
        ElabPolicy,
        JobPolicy,
        ResolvedCase,
        SeedSpec,
        SimulationPolicy,
        WaveformPolicy,
    )
    from .errors import ConfigError
except ImportError:  # pragma: no cover - direct script imports
    from config_model import (
        CompilePolicy,
        CoveragePolicy,
        ElabPolicy,
        JobPolicy,
        ResolvedCase,
        SeedSpec,
        SimulationPolicy,
        WaveformPolicy,
    )
    from errors import ConfigError


def _finish(lines: list[str]) -> str:
    text = "\n".join(lines).replace("\r\n", "\n").replace("\r", "\n")
    return text.rstrip("\n") + "\n"


def _quoted(value: str | Path) -> str:
    return shlex.quote(str(value))


def _variable(lines: list[str], name: str, values: tuple[str, ...]) -> None:
    for value in values:
        lines.append(f"{name} += {value}")


def _recipe(lines: list[str], commands: tuple[str, ...]) -> None:
    command_lines = [
        line
        for command in commands
        for line in command.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if line.strip()
    ]
    if not command_lines:
        lines.append("\t@true")
        return
    lines.extend(f"\t{line}" for line in command_lines)


def _log_check_command(
    rule: Path, check_file: Path, output_log: Path, check_type: int
) -> str:
    return (
        f"qrun_logchk --rule {_quoted(rule)} --check_file {_quoted(check_file)} "
        f"--log {_quoted(output_log)} --type {check_type}"
    )


def render_compile_makefile(
    policy: CompilePolicy,
    *,
    language: str,
    mode_dir: Path,
    check_rule: Path,
) -> str:
    """Render either the HDL or HVL vlogan Makefile."""
    if language not in {"hdl", "hvl"}:
        raise ValueError("language must be 'hdl' or 'hvl'")
    library = f"{language}_top_lib"
    pre = getattr(policy, f"pre_{language}_com_opts")
    options = getattr(policy, f"{language}_com_opts")
    post = getattr(policy, f"post_{language}_com_opts")
    log = mode_dir / f"{library}.com.log"
    check_log = mode_dir / f"{library}.com.chk.log"
    pre_target = f"pre_{language}_com_opts"
    com_target = f"{language}_com"
    post_target = f"post_{language}_com_opts"
    check_target = f"{language}_com_chk"

    lines = [f".PHONY: {pre_target}", f"{pre_target}:"]
    _recipe(lines, pre)
    lines.append("")
    _variable(lines, "com_opts", options)
    lines.extend(
        [
            f"com_opts += -l {_quoted(log)}",
            f"com_opts += -work {library}",
            "",
            f".PHONY: {com_target}",
            f"{com_target}:",
            "\tvlogan ${com_opts}",
            "",
            f".PHONY: {post_target}",
            f"{post_target}:",
        ]
    )
    _recipe(lines, post)
    lines.extend(
        [
            "",
            f".PHONY: {check_target}",
            f"{check_target}:",
            f"\t{_log_check_command(check_rule, log, check_log, 1)}",
            "",
            ".PHONY: run",
            f"run: {pre_target} {com_target} {post_target} {check_target}",
        ]
    )
    return _finish(lines)


def render_synopsys_setup() -> str:
    return _finish(
        [
            "WORK > DEFAULT",
            "DEFAULT: ./work",
            "HDL_TOP_LIB: ./hdl_top_lib",
            "HVL_TOP_LIB: ./hvl_top_lib",
        ]
    )


def _coverage_options(
    policy: CoveragePolicy, *, output_dir: Path, case_id: str | None = None
) -> list[str]:
    options = [*policy.cov_opts, *policy.cov_hier]
    options.extend(
        [
            f"-cm_dir {_quoted(output_dir / 'cov.vdb')}",
            f"-cm_log {_quoted(output_dir / 'cov.log')}",
        ]
    )
    if case_id is not None:
        options.append(f"-cm_test {case_id}")
    return options


def render_elab_makefile(
    policy: ElabPolicy,
    coverage: CoveragePolicy,
    *,
    mode_dir: Path,
    check_rule: Path,
) -> str:
    log = mode_dir / "elab.log"
    check_log = mode_dir / "elab.chk.log"
    lines = [".PHONY: pre_elab_opts", "pre_elab_opts:"]
    _recipe(lines, policy.pre_elab_opts)
    lines.append("")
    _variable(lines, "elab_opts", policy.elab_opts)
    for top in policy.tops:
        lines.append(f"elab_opts += -top {top}")
    lines.extend(
        [
            f"elab_opts += -l {_quoted(log)}",
            f"elab_opts += -o {_quoted(mode_dir / 'simv')}",
            "",
        ]
    )
    for option in _coverage_options(coverage, output_dir=mode_dir):
        lines.append(f"cov_opts += {option}")
    lines.extend(
        [
            "",
            ".PHONY: elab",
            "elab:",
            "\tvcs ${elab_opts} ${cov_opts}",
            "",
            ".PHONY: post_elab_opts",
            "post_elab_opts:",
        ]
    )
    _recipe(lines, policy.post_elab_opts)
    lines.extend(
        [
            "",
            ".PHONY: elab_chk",
            "elab_chk:",
            f"\t{_log_check_command(check_rule, log, check_log, 2)}",
            "",
            ".PHONY: run",
            "run: pre_elab_opts elab post_elab_opts elab_chk",
        ]
    )
    return _finish(lines)


def _verbosity_option(value: str | None) -> tuple[str, ...]:
    if value is None:
        return ()
    if value.startswith("+"):
        return (value,)
    return (f"+UVM_VERBOSITY={value}",)


def render_sim_makefile(
    policy: SimulationPolicy,
    case: ResolvedCase,
    seed: SeedSpec,
    coverage: CoveragePolicy,
    *,
    mode_dir: Path,
    run_dir: Path,
    check_rule: Path,
) -> str:
    sim_log = run_dir / "sim.log"
    check_log = run_dir / "sim.chk.log"
    sim_options = (
        *policy.sim_opts,
        *_verbosity_option(policy.sim_verb),
        *case.sim_opts,
        f"-ucli -i {_quoted(run_dir / 'sim.do')}",
        seed.vcs_option,
        f"+UVM_TESTNAME={case.test_case}",
        f"-l {_quoted(sim_log)}",
    )
    lines = [
        ".PHONY: run_verdi",
        "run_verdi:",
        f"\tverdi -ssf {_quoted(run_dir / 'wave.fsdb')} "
        f"-dbdir {_quoted(mode_dir / 'simv.daidir')} &",
        "",
        ".PHONY: pre_sim_opts",
        "pre_sim_opts:",
    ]
    _recipe(lines, policy.pre_sim_opts)
    lines.append("")
    _variable(lines, "sim_opts", sim_options)
    lines.append("")
    for option in _coverage_options(
        coverage, output_dir=run_dir, case_id=case.case_id
    ):
        lines.append(f"cov_opts += {option}")
    lines.extend(
        [
            "",
            ".PHONY: sim",
            "sim:",
            f"\t{_quoted(mode_dir / 'simv')} ${{sim_opts}} ${{cov_opts}}",
            "",
            ".PHONY: post_sim_opts",
            "post_sim_opts:",
        ]
    )
    _recipe(lines, policy.post_sim_opts)
    lines.extend(
        [
            "",
            ".PHONY: sim_chk",
            "sim_chk:",
            f"\t{_log_check_command(check_rule, sim_log, check_log, 3)}",
            "",
            ".PHONY: run",
            "run: pre_sim_opts sim post_sim_opts sim_chk",
        ]
    )
    return _finish(lines)


def render_sim_do(policy: WaveformPolicy) -> str:
    text = policy.dump_opts.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ConfigError("waveform dump_opts must not be empty")
    return text.rstrip("\n") + "\n"


def render_submission_script(job: JobPolicy, makefile: Path) -> str:
    job_command = " ".join(
        line.strip()
        for line in job.job_opts.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if line.strip()
    )
    if not job_command:
        raise ConfigError("job_opts must contain at least one command token")
    return _finish(
        ["#!/usr/bin/env csh", f"{job_command} make -f {_quoted(makefile)} run"]
    )


def validate_rendered_text(name: str, text: str) -> None:
    """Reject incomplete or unsafe render results before any file is written."""
    if "\0" in text:
        raise ConfigError(f"rendered file {name} contains NUL")
    if not text.endswith("\n"):
        raise ConfigError(f"rendered file {name} has no trailing newline")
    if name.endswith(".mk"):
        if ".PHONY: run" not in text or "\nrun:" not in text:
            raise ConfigError(f"rendered Makefile {name} has no run target")
        recipe_lines = [line for line in text.splitlines() if line.startswith("\t")]
        if not recipe_lines:
            raise ConfigError(f"rendered Makefile {name} has no tabbed recipe")
    if name == "sim.mk":
        if "${sim_opts}" not in text or "+ntb_random_seed" not in text:
            raise ConfigError("rendered sim.mk is missing simulation or seed options")
