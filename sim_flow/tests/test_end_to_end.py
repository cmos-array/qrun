from __future__ import annotations

import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from sim_flow.config_model import RunRequest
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

    def test_demo_uses_configured_seed_and_generates_ten_files(self) -> None:
        validator = FlowValidator(self.regress)
        plan = validator.build_plan(
            RunRequest("demo", "demo_sanity", "demo_smoke_test"), self.work
        )
        result = generate(plan, now=datetime(2026, 8, 10, 14, 27, 29))
        case_dir = result.mode_dir / "demo_smoke_test_123456"
        self.assertTrue(case_dir.is_dir())
        self.assertEqual(len(result.files), 10)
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


if __name__ == "__main__":
    unittest.main()

