from __future__ import annotations

import unittest
from unittest.mock import patch

from sim_flow import qrun
from sim_flow.errors import CliError


class CliTests(unittest.TestCase):
    def test_show_scope_and_conflicts(self) -> None:
        args = qrun.parse_cli(["-s", "-sl", "demo", "-sm", "demo_sanity"])
        self.assertTrue(args.show)
        with self.assertRaises(CliError):
            qrun.parse_cli(["-s", "-sm", "demo_sanity"])
        with self.assertRaises(CliError):
            qrun.parse_cli(["-s", "-ci", "smoke"])

    def test_generation_requires_all_selectors(self) -> None:
        with self.assertRaises(CliError):
            qrun.parse_cli(["-sl", "demo"])

    def test_seed_range(self) -> None:
        with self.assertRaises(CliError):
            qrun.parse_cli(
                ["-sl", "demo", "-sm", "mode", "-ci", "case", "-seed", "0"]
            )

    def test_precheck_failure_stops_before_cli_parsing(self) -> None:
        with (
            patch.object(qrun, "run_precheck", return_value=4),
            patch.object(qrun, "parse_cli") as parse_cli,
        ):
            self.assertEqual(qrun.main(["bad"]), 4)
        parse_cli.assert_not_called()


if __name__ == "__main__":
    unittest.main()

