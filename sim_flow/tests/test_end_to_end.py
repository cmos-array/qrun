from __future__ import annotations

import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sim_flow import renderers
from sim_flow.config_model import RunRequest
from sim_flow.errors import ConfigError
from sim_flow.generator import generate
from sim_flow.validator import FlowValidator


class EndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        source = Path(__file__).resolve().parents[2] / "src" / "config" / "regress"
        self.regress = self.root / "regress"
        shutil.copytree(source, self.regress)
        self.work = self.root / "work"
        self.work.mkdir()

    def test_demo_uses_configured_seed_and_generates_enabled_files(self) -> None:
        validator = FlowValidator(self.regress)
        plan = validator.build_plan(
            RunRequest("demo", "demo_sanity", "demo_smoke_test"), self.work
        )
        result = generate(plan, now=datetime(2026, 8, 10, 14, 27, 29))
        case_dir = result.mode_dir / "demo_smoke_test_123456"
        self.assertTrue(case_dir.is_dir())
        names = {path.name for path in result.files}
        self.assertEqual(len(result.files), 8)
        self.assertIn("hvl_top_lib.com.mk", names)
        self.assertIn("hvl_com.csh", names)
        self.assertNotIn("hdl_top_lib.com.mk", names)
        self.assertNotIn("hdl_com.csh", names)
        sim_makefile = (case_dir / "sim.mk").read_text(encoding="utf-8")
        self.assertIn("+ntb_random_seed=123456", sim_makefile)
        self.assertNotIn("+ntb_random_seed_automatic", sim_makefile)

    def test_cli_seed_overrides_case_seed(self) -> None:
        plan = FlowValidator(self.regress).build_plan(
            RunRequest("demo", "demo_sanity", "demo_smoke_test", 987654),
            self.work,
        )
        result = generate(plan, now=datetime(2026, 8, 10, 14, 27, 30))
        case_dir = result.mode_dir / "demo_smoke_test_987654"
        sim_makefile = (case_dir / "sim.mk").read_text(encoding="utf-8")
        self.assertIn("+ntb_random_seed=987654", sim_makefile)
        self.assertNotIn("+ntb_random_seed=123456", sim_makefile)

    def test_count_generates_independent_automatic_runs(self) -> None:
        test_list = self.regress / "test_list" / "demo_sanity.toml"
        content = test_list.read_text(encoding="utf-8").replace("count=1", "count=3")
        test_list.write_text(content, encoding="utf-8")
        plan = FlowValidator(self.regress).build_plan(
            RunRequest("demo", "demo_sanity", "demo_smoke_test", 987654),
            self.work,
        )
        result = generate(plan, now=datetime(2026, 8, 10, 14, 27, 31))
        for index in range(3):
            case_dir = result.mode_dir / f"demo_smoke_test_randseed_{index}"
            sim_makefile = (case_dir / "sim.mk").read_text(encoding="utf-8")
            self.assertIn("+ntb_random_seed_automatic", sim_makefile)
            self.assertNotIn("987654", sim_makefile)
            self.assertNotIn("123456", sim_makefile)

    def test_coverage_reference_is_optional(self) -> None:
        summary = self.regress / "summary_list" / "demo.toml"
        content = summary.read_text(encoding="utf-8")
        content = "\n".join(
            line for line in content.splitlines() if not line.startswith("cov_grp_opts")
        ) + "\n"
        summary.write_text(content, encoding="utf-8")
        (self.regress / "build" / "demo.cov.toml").unlink()

        plan = FlowValidator(self.regress).build_plan(
            RunRequest("demo", "demo_sanity", "demo_smoke_test"), self.work
        )
        self.assertIsNone(plan.coverage)
        result = generate(plan, now=datetime(2026, 8, 10, 14, 27, 32))
        case_dir = result.mode_dir / "demo_smoke_test_123456"
        elab_makefile = (result.mode_dir / "elab.mk").read_text(encoding="utf-8")
        sim_makefile = (case_dir / "sim.mk").read_text(encoding="utf-8")
        for text in (elab_makefile, sim_makefile):
            self.assertNotIn("cov_opts", text)
            self.assertNotIn("-cm_", text)
            self.assertNotIn("cov.vdb", text)
            self.assertNotIn("cov.log", text)
        self.assertIn("\tvcs ${elab_opts}\n", elab_makefile)
        self.assertIn("${sim_opts}\n", sim_makefile)

    def test_compile_makefiles_follow_main_option_presence(self) -> None:
        compile_path = self.regress / "build" / "demo.com.toml"
        original = compile_path.read_text(encoding="utf-8")
        marker = "hvl_com_opts = ["
        start = original.index(marker)
        end = original.index("\n]\n", start) + len("\n]\n")
        hvl_block = original[start:end]
        cases = (
            ("hvl", hvl_block, False, True),
            ("hdl", hvl_block.replace(marker, "hdl_com_opts = [", 1), True, False),
            ("both", "hdl_com_opts = ['+HDL']\n" + hvl_block, True, True),
            ("neither", "", False, False),
        )

        for offset, (label, replacement, expect_hdl, expect_hvl) in enumerate(cases):
            with self.subTest(label=label):
                compile_path.write_text(
                    original[:start] + replacement + original[end:], encoding="utf-8"
                )
                if label == "neither":
                    (self.regress / "build" / "default.com.chk.toml").unlink()
                plan = FlowValidator(self.regress).build_plan(
                    RunRequest("demo", "demo_sanity", "demo_smoke_test"), self.work
                )
                result = generate(
                    plan, now=datetime(2026, 8, 10, 14, 28, offset)
                )
                names = {path.name for path in result.files}
                self.assertEqual("hdl_top_lib.com.mk" in names, expect_hdl)
                self.assertEqual("hdl_com.csh" in names, expect_hdl)
                self.assertEqual("hvl_top_lib.com.mk" in names, expect_hvl)
                self.assertEqual("hvl_com.csh" in names, expect_hvl)
                self.assertIn("elab.mk", names)
                self.assertIn("sim.mk", names)

    def test_template_failures_leave_no_visible_output(self) -> None:
        source_templates = Path(renderers.__file__).resolve().parent / "templates"
        plan = FlowValidator(self.regress).build_plan(
            RunRequest("demo", "demo_sanity", "demo_smoke_test"), self.work
        )
        for failure in ("missing", "syntax", "undefined"):
            with self.subTest(failure=failure):
                template_dir = self.root / f"templates-{failure}"
                shutil.copytree(source_templates, template_dir)
                sim_template = template_dir / "sim.mk.j2"
                if failure == "missing":
                    sim_template.unlink()
                elif failure == "syntax":
                    sim_template.write_text("{% if broken %}\n", encoding="utf-8")
                else:
                    sim_template.write_text(
                        sim_template.read_text(encoding="utf-8")
                        + "{{ missing_template_value }}\n",
                        encoding="utf-8",
                    )
                with (
                    patch.object(renderers, "TEMPLATE_DIR", template_dir),
                    self.assertRaises(ConfigError),
                ):
                    generate(plan, now=datetime(2026, 8, 10, 14, 29, 0))
                self.assertEqual(list(self.work.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
