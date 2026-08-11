from __future__ import annotations

import unittest
from pathlib import Path

from jinja2 import StrictUndefined

from sim_flow.config_loader import ConfigReference
from sim_flow.config_model import (
    CoveragePolicy,
    ElabPolicy,
    ResolvedCase,
    SeedSpec,
    SimulationPolicy,
    WaveformPolicy,
)
from sim_flow.renderers import (
    create_template_environment,
    render_elab_makefile,
    render_sim_do,
    render_sim_makefile,
)


class RendererTests(unittest.TestCase):
    def setUp(self) -> None:
        self.case = ResolvedCase(
            case_id="smoke",
            test_case="tc_smoke",
            waveform_file="demo.wav.toml",
            simulation_ref=ConfigReference("demo.sim.toml", "DEFAULT"),
            sim_opts=("+CASE",),
            count=1,
            configured_seed=123,
        )
        self.policy = SimulationPolicy((), ("+BASE",), (), None)
        self.coverage = CoveragePolicy(("-cm line",), ())

    def test_sim_option_order_and_recipe_tabs(self) -> None:
        text = render_sim_makefile(
            self.policy,
            self.case,
            SeedSpec(False, 123, "123", None),
            self.coverage,
            mode_dir=Path("/work/mode"),
            run_dir=Path("/work/mode/smoke_123"),
            check_rule=Path("/cfg/default.sim.chk.toml"),
        )
        expected = [
            "sim_opts += +BASE",
            "sim_opts += +CASE",
            "sim_opts += -ucli",
            "sim_opts += +ntb_random_seed=123",
            "sim_opts += +UVM_TESTNAME=tc_smoke",
            "sim_opts += -l",
        ]
        positions = [text.index(fragment) for fragment in expected]
        self.assertEqual(positions, sorted(positions))
        sim_recipe = next(
            line
            for line in text.splitlines()
            if line.startswith("\t") and "${sim_opts} ${cov_opts}" in line
        )
        self.assertIn("simv", sim_recipe)
        self.assertTrue(text.endswith("\n"))

    def test_automatic_seed_does_not_render_a_number(self) -> None:
        text = render_sim_makefile(
            self.policy,
            self.case,
            SeedSpec(True, None, "randseed", None),
            self.coverage,
            mode_dir=Path("/work/mode"),
            run_dir=Path("/work/mode/smoke_randseed"),
            check_rule=Path("/cfg/default.sim.chk.toml"),
        )
        self.assertIn("+ntb_random_seed_automatic", text)
        self.assertNotIn("+ntb_random_seed=123", text)

    def test_sim_do_preserves_order_and_normalizes_newline(self) -> None:
        text = render_sim_do(WaveformPolicy("first\r\nsecond\r\n"))
        self.assertEqual(text, "first\nsecond\n")

    def test_coverage_disabled_omits_variable_and_reference(self) -> None:
        elab = render_elab_makefile(
            ElabPolicy((), ("-full64",), (), ("harness",)),
            None,
            mode_dir=Path("/work/mode"),
            check_rule=Path("/cfg/default.elab.chk.toml"),
        )
        simulation = render_sim_makefile(
            self.policy,
            self.case,
            SeedSpec(False, 123, "123", None),
            None,
            mode_dir=Path("/work/mode"),
            run_dir=Path("/work/mode/smoke_123"),
            check_rule=Path("/cfg/default.sim.chk.toml"),
        )
        self.assertNotIn("cov_opts", elab)
        self.assertNotIn("cov_opts", simulation)
        self.assertIn("\tvcs ${elab_opts}\n", elab)
        sim_recipe = next(
            line
            for line in simulation.splitlines()
            if line.startswith("\t") and "${sim_opts}" in line
        )
        self.assertTrue(sim_recipe.endswith(" ${sim_opts}"))

    def test_template_environment_uses_strict_undefined_and_lf(self) -> None:
        environment = create_template_environment()
        self.assertIs(environment.undefined, StrictUndefined)
        self.assertEqual(environment.newline_sequence, "\n")
        self.assertTrue(environment.keep_trailing_newline)


if __name__ == "__main__":
    unittest.main()
