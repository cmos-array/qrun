from __future__ import annotations

import unittest
from pathlib import Path

from sim_flow.config_loader import ConfigReference
from sim_flow.config_model import (
    ResolvedCase,
    expand_seed_specs,
    parse_compile_policy,
    parse_mode,
)
from sim_flow.validator import truncated


class ValidatorTests(unittest.TestCase):
    def make_case(self, *, count: int = 1, seed: int | None = None) -> ResolvedCase:
        return ResolvedCase(
            case_id="case",
            test_case="tc_case",
            waveform_file="wave.toml",
            simulation_ref=ConfigReference("sim.toml", "DEFAULT"),
            sim_opts=(),
            count=count,
            configured_seed=seed,
        )

    def test_seed_priority(self) -> None:
        configured = expand_seed_specs(self.make_case(seed=123), None)
        overridden = expand_seed_specs(self.make_case(seed=123), 456)
        automatic = expand_seed_specs(self.make_case(), None)
        self.assertEqual(configured[0].value, 123)
        self.assertEqual(overridden[0].value, 456)
        self.assertTrue(automatic[0].automatic)
        self.assertEqual(automatic[0].directory_token, "randseed")

    def test_multiple_runs_always_use_automatic_seeds(self) -> None:
        seeds = expand_seed_specs(self.make_case(count=3, seed=123), 456)
        self.assertEqual([seed.count_token for seed in seeds], [0, 1, 2])
        self.assertTrue(all(seed.automatic for seed in seeds))
        self.assertTrue(all(seed.directory_token == "randseed" for seed in seeds))

    def test_show_truncation_is_applied_per_group(self) -> None:
        self.assertEqual(truncated(list(range(20))), list(range(20)))
        result = truncated(list(range(25)))
        self.assertEqual(result[:10], list(range(10)))
        self.assertEqual(result[10], "... omitted 5 item(s) ...")
        self.assertEqual(result[-10:], list(range(15, 25)))

    def test_optional_mode_coverage_and_compile_presence(self) -> None:
        path = Path("config.toml")
        mode = parse_mode(
            "mode",
            {
                "test_list": "tests",
                "com_grp_opts": "build::DEFAULT",
                "elab_grp_opts": "elab::DEFAULT",
                "job_grp_opts": "job::DEFAULT",
            },
            path,
        )
        compile_policy = parse_compile_policy(
            {"pre_hdl_com_opts": "prepare", "hvl_com_opts": "+HVL"},
            path,
            "DEFAULT",
        )
        self.assertIsNone(mode.coverage_ref)
        self.assertFalse(compile_policy.has_hdl_com_opts)
        self.assertTrue(compile_policy.has_hvl_com_opts)


if __name__ == "__main__":
    unittest.main()
