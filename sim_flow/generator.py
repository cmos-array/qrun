"""Transactional output planning, rendering, and atomic publication."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

try:
    from .config_model import GenerationPlan, SeedSpec
    from .errors import ConfigError, OutputError, QrunError
    from .renderers import (
        render_compile_makefile,
        render_elab_makefile,
        render_sim_do,
        render_sim_makefile,
        render_submission_script,
        render_synopsys_setup,
        validate_makefile_templates,
        validate_rendered_text,
    )
except ImportError:  # pragma: no cover - direct script imports
    from config_model import GenerationPlan, SeedSpec
    from errors import ConfigError, OutputError, QrunError
    from renderers import (
        render_compile_makefile,
        render_elab_makefile,
        render_sim_do,
        render_sim_makefile,
        render_submission_script,
        render_synopsys_setup,
        validate_makefile_templates,
        validate_rendered_text,
    )


@dataclass(frozen=True)
class RenderedFile:
    relative_path: Path
    text: str
    executable: bool = False


@dataclass(frozen=True)
class GenerationResult:
    output_root: Path
    mode_dir: Path
    files: tuple[Path, ...]


def _case_directory_name(case_id: str, seed: SeedSpec) -> str:
    name = f"{case_id}_{seed.directory_token}"
    if seed.count_token is not None:
        name += f"_{seed.count_token}"
    return name


def _add_file(
    files: dict[Path, RenderedFile],
    relative_path: Path,
    text: str,
    *,
    executable: bool = False,
) -> None:
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise OutputError(f"unsafe generated path: {relative_path}")
    if relative_path in files:
        raise OutputError(f"duplicate generated path: {relative_path}")
    validate_rendered_text(relative_path.name, text)
    files[relative_path] = RenderedFile(relative_path, text, executable)


def render_generation(
    plan: GenerationPlan, output_root: Path
) -> dict[Path, RenderedFile]:
    """Render and validate the full file set without touching the filesystem."""
    validate_makefile_templates()
    mode_relative = Path(plan.mode.name)
    mode_dir = output_root / mode_relative
    files: dict[Path, RenderedFile] = {}

    hdl_makefile = mode_dir / "hdl_top_lib.com.mk"
    hvl_makefile = mode_dir / "hvl_top_lib.com.mk"
    elab_makefile = mode_dir / "elab.mk"
    compile_enabled = (
        plan.compile.has_hdl_com_opts or plan.compile.has_hvl_com_opts
    )
    if compile_enabled and plan.compile_check is None:
        raise ConfigError("compile log-check rule is missing")
    if plan.compile.has_hdl_com_opts:
        assert plan.compile_check is not None
        _add_file(
            files,
            mode_relative / hdl_makefile.name,
            render_compile_makefile(
                plan.compile,
                language="hdl",
                mode_dir=mode_dir,
                check_rule=plan.compile_check,
            ),
        )
    if plan.compile.has_hvl_com_opts:
        assert plan.compile_check is not None
        _add_file(
            files,
            mode_relative / hvl_makefile.name,
            render_compile_makefile(
                plan.compile,
                language="hvl",
                mode_dir=mode_dir,
                check_rule=plan.compile_check,
            ),
        )
    _add_file(
        files,
        mode_relative / elab_makefile.name,
        render_elab_makefile(
            plan.elab,
            plan.coverage,
            mode_dir=mode_dir,
            check_rule=plan.elab_check,
        ),
    )
    _add_file(
        files,
        mode_relative / "synopsys_sim.setup",
        render_synopsys_setup(),
    )
    submission_scripts: list[tuple[str, Path]] = []
    if plan.compile.has_hdl_com_opts:
        submission_scripts.append(("hdl_com.csh", hdl_makefile))
    if plan.compile.has_hvl_com_opts:
        submission_scripts.append(("hvl_com.csh", hvl_makefile))
    submission_scripts.append(("elab.csh", elab_makefile))
    for script_name, makefile in submission_scripts:
        _add_file(
            files,
            mode_relative / script_name,
            render_submission_script(plan.job, makefile),
            executable=True,
        )

    for seed in plan.seeds:
        case_name = _case_directory_name(plan.case.case_id, seed)
        case_relative = mode_relative / case_name
        run_dir = output_root / case_relative
        sim_makefile = run_dir / "sim.mk"
        _add_file(
            files,
            case_relative / "sim.mk",
            render_sim_makefile(
                plan.simulation,
                plan.case,
                seed,
                plan.coverage,
                mode_dir=mode_dir,
                run_dir=run_dir,
                check_rule=plan.simulation_check,
            ),
        )
        _add_file(
            files,
            case_relative / "sim.do",
            render_sim_do(plan.waveform),
        )
        _add_file(
            files,
            case_relative / "sim.csh",
            render_submission_script(plan.job, sim_makefile),
            executable=True,
        )
    return files


def _cleanup_temp(temp_root: Path, work_path: Path) -> None:
    try:
        temp_root.resolve(strict=False).relative_to(work_path.resolve())
    except ValueError:
        return
    if temp_root.name.startswith(".") and ".tmp-" in temp_root.name:
        shutil.rmtree(temp_root, ignore_errors=True)


def _write_transaction(
    files: dict[Path, RenderedFile], target_root: Path, work_path: Path
) -> tuple[Path, ...]:
    if target_root.exists():
        raise OutputError(
            "output directory already exists; retry after the timestamp changes",
            file=target_root,
        )
    try:
        temp_root = Path(
            tempfile.mkdtemp(prefix=f".{target_root.name}.tmp-", dir=work_path)
        ).resolve()
    except OSError as exc:
        raise OutputError(
            f"cannot create temporary output directory: {exc}", file=work_path
        ) from exc
    try:
        for relative_path in sorted(files, key=lambda path: str(path)):
            rendered = files[relative_path]
            destination = temp_root / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            data = rendered.text.encode("utf-8")
            with destination.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if rendered.executable:
                destination.chmod(destination.stat().st_mode | stat.S_IXUSR)

        if target_root.exists():
            raise OutputError(
                "output directory appeared during generation; refusing to overwrite it",
                file=target_root,
            )
        temp_root.rename(target_root)
        return tuple(target_root / path for path in sorted(files, key=lambda p: str(p)))
    except QrunError:
        _cleanup_temp(temp_root, work_path)
        raise
    except OSError as exc:
        _cleanup_temp(temp_root, work_path)
        raise OutputError(f"cannot publish generated files: {exc}", file=target_root) from exc


def generate(plan: GenerationPlan, *, now: datetime | None = None) -> GenerationResult:
    """Render everything in memory and atomically publish one timestamped run."""
    timestamp = (now or datetime.now()).strftime("%Y_%m_%d__%H_%M_%S")
    target_root = (
        plan.work_path / f"{plan.request.summary_list}_{timestamp}"
    ).resolve(strict=False)
    try:
        target_root.relative_to(plan.work_path.resolve())
    except ValueError as exc:
        raise OutputError("planned output escapes WORK_PATH", file=target_root) from exc
    if target_root.exists():
        raise OutputError(
            "output directory already exists; retry after the timestamp changes",
            file=target_root,
        )

    files = render_generation(plan, target_root)
    published = _write_transaction(files, target_root, plan.work_path)
    return GenerationResult(target_root, target_root / plan.mode.name, published)
