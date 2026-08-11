"""Jinja2 Makefile rendering and pure text renderers for auxiliary files."""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from jinja2 import (
    Environment,
    FileSystemLoader,
    StrictUndefined,
    TemplateError,
    TemplateNotFound,
)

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


TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
MAKEFILE_TEMPLATES = ("com.mk.j2", "elab.mk.j2", "sim.mk.j2")


def _finish(lines: list[str]) -> str:
    text = "\n".join(lines).replace("\r\n", "\n").replace("\r", "\n")
    return text.rstrip("\n") + "\n"


def _quoted(value: str | Path) -> str:
    return shlex.quote(str(value))


def create_template_environment(template_dir: Path | None = None) -> Environment:
    """Create the deterministic strict environment used for every Makefile."""
    directory = (template_dir or TEMPLATE_DIR).resolve(strict=False)
    return Environment(
        loader=FileSystemLoader(str(directory)),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
        newline_sequence="\n",
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _template_path(name: str, template_dir: Path | None) -> Path:
    return ((template_dir or TEMPLATE_DIR) / name).resolve(strict=False)


def _render_template(
    name: str,
    context: Mapping[str, Any],
    *,
    template_dir: Path | None = None,
) -> str:
    environment = create_template_environment(template_dir)
    path = _template_path(name, template_dir)
    try:
        template = environment.get_template(name)
        return template.render(**context)
    except (TemplateNotFound, TemplateError, OSError, UnicodeError) as exc:
        raise ConfigError(f"cannot render Jinja2 template: {exc}", file=path) from exc


def validate_makefile_templates(*, template_dir: Path | None = None) -> None:
    """Load and parse every Makefile template before output publication."""
    environment = create_template_environment(template_dir)
    for name in MAKEFILE_TEMPLATES:
        path = _template_path(name, template_dir)
        try:
            environment.get_template(name)
        except (TemplateNotFound, TemplateError, OSError, UnicodeError) as exc:
            raise ConfigError(
                f"cannot load Jinja2 template: {exc}", file=path
            ) from exc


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
    template_dir: Path | None = None,
) -> str:
    """Render either the HDL or HVL vlogan Makefile."""
    if language not in {"hdl", "hvl"}:
        raise ValueError("language must be 'hdl' or 'hvl'")
    library = f"{language}_top_lib"
    log = mode_dir / f"{library}.com.log"
    context = {
        "pre_target": f"pre_{language}_com_opts",
        "compile_target": f"{language}_com",
        "post_target": f"post_{language}_com_opts",
        "check_target": f"{language}_com_chk",
        "pre_commands": getattr(policy, f"pre_{language}_com_opts"),
        "compile_options": getattr(policy, f"{language}_com_opts"),
        "post_commands": getattr(policy, f"post_{language}_com_opts"),
        "compile_log": _quoted(log),
        "library": library,
        "check_command": _log_check_command(
            check_rule,
            log,
            mode_dir / f"{library}.com.chk.log",
            1,
        ),
    }
    return _render_template("com.mk.j2", context, template_dir=template_dir)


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
) -> tuple[str, ...]:
    options = [*policy.cov_opts, *policy.cov_hier]
    options.extend(
        [
            f"-cm_dir {_quoted(output_dir / 'cov.vdb')}",
            f"-cm_log {_quoted(output_dir / 'cov.log')}",
        ]
    )
    if case_id is not None:
        options.append(f"-cm_test {case_id}")
    return tuple(options)


def render_elab_makefile(
    policy: ElabPolicy,
    coverage: CoveragePolicy | None,
    *,
    mode_dir: Path,
    check_rule: Path,
    template_dir: Path | None = None,
) -> str:
    log = mode_dir / "elab.log"
    coverage_enabled = coverage is not None
    context = {
        "pre_commands": policy.pre_elab_opts,
        "elab_options": policy.elab_opts,
        "tops": policy.tops,
        "elab_log": _quoted(log),
        "simv_path": _quoted(mode_dir / "simv"),
        "coverage_enabled": coverage_enabled,
        "coverage_options": (
            _coverage_options(coverage, output_dir=mode_dir)
            if coverage is not None
            else ()
        ),
        "post_commands": policy.post_elab_opts,
        "check_command": _log_check_command(
            check_rule, log, mode_dir / "elab.chk.log", 2
        ),
    }
    return _render_template("elab.mk.j2", context, template_dir=template_dir)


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
    coverage: CoveragePolicy | None,
    *,
    mode_dir: Path,
    run_dir: Path,
    check_rule: Path,
    template_dir: Path | None = None,
) -> str:
    sim_log = run_dir / "sim.log"
    sim_options = (
        *policy.sim_opts,
        *_verbosity_option(policy.sim_verb),
        *case.sim_opts,
        f"-ucli -i {_quoted(run_dir / 'sim.do')}",
        seed.vcs_option,
        f"+UVM_TESTNAME={case.test_case}",
        f"-l {_quoted(sim_log)}",
    )
    context = {
        "wave_path": _quoted(run_dir / "wave.fsdb"),
        "simv_daidir": _quoted(mode_dir / "simv.daidir"),
        "pre_commands": policy.pre_sim_opts,
        "sim_options": sim_options,
        "coverage_enabled": coverage is not None,
        "coverage_options": (
            _coverage_options(coverage, output_dir=run_dir, case_id=case.case_id)
            if coverage is not None
            else ()
        ),
        "simv_path": _quoted(mode_dir / "simv"),
        "post_commands": policy.post_sim_opts,
        "check_command": _log_check_command(
            check_rule, sim_log, run_dir / "sim.chk.log", 3
        ),
    }
    rendered = _render_template("sim.mk.j2", context, template_dir=template_dir)
    if seed.vcs_option not in rendered:
        raise ConfigError(
            f"rendered sim.mk is missing expected seed option {seed.vcs_option!r}"
        )
    unexpected_seed = (
        "+ntb_random_seed=" if seed.automatic else "+ntb_random_seed_automatic"
    )
    if unexpected_seed in rendered:
        raise ConfigError(
            f"rendered sim.mk contains conflicting seed option {unexpected_seed!r}"
        )
    return rendered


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
        if not any(line.startswith("\t") for line in text.splitlines()):
            raise ConfigError(f"rendered Makefile {name} has no tabbed recipe")
    if name.endswith(".com.mk") and "\tvlogan ${com_opts}" not in text:
        raise ConfigError(f"rendered compile Makefile {name} has no vlogan command")
    if name == "elab.mk" and "\tvcs ${elab_opts}" not in text:
        raise ConfigError("rendered elab.mk has no vcs command")
    if name == "sim.mk":
        if "${sim_opts}" not in text or "+ntb_random_seed" not in text:
            raise ConfigError("rendered sim.mk is missing simulation or seed options")
