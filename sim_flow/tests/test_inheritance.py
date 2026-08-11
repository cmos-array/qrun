from __future__ import annotations

import unittest
from pathlib import Path

from sim_flow.errors import ConfigError
from sim_flow.inheritance import resolve_inheritance


class InheritanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path("policy.toml")

    def test_parent_options_are_followed_by_child_options(self) -> None:
        resolved = resolve_inheritance(
            {
                "BASE": {"sim_opts": "+BASE", "seed": 10},
                "CHILD": {
                    "extends": "BASE",
                    "sim_opts": ["+CHILD_A", "+CHILD_B"],
                    "seed": 20,
                },
            },
            self.path,
        )
        self.assertEqual(
            resolved["CHILD"]["sim_opts"],
            ["+BASE", "+CHILD_A", "+CHILD_B"],
        )
        self.assertEqual(resolved["CHILD"]["seed"], 20)
        self.assertNotIn("extends", resolved["CHILD"])

    def test_cycle_reports_complete_chain(self) -> None:
        with self.assertRaisesRegex(ConfigError, r"A -> B -> C -> A"):
            resolve_inheritance(
                {
                    "A": {"extends": "B"},
                    "B": {"extends": "C"},
                    "C": {"extends": "A"},
                },
                self.path,
            )

    def test_depth_ten_passes_and_eleven_fails(self) -> None:
        allowed = {f"T{i}": {"extends": f"T{i + 1}"} for i in range(10)}
        allowed["T10"] = {}
        self.assertIn("T0", resolve_inheritance(allowed, self.path))

        too_deep = {f"T{i}": {"extends": f"T{i + 1}"} for i in range(11)}
        too_deep["T11"] = {}
        with self.assertRaisesRegex(ConfigError, r"depth exceeds 10.*T0"):
            resolve_inheritance(too_deep, self.path)

    def test_incompatible_inherited_scalar_type_fails(self) -> None:
        with self.assertRaisesRegex(ConfigError, "must be an integer"):
            resolve_inheritance(
                {
                    "BASE": {"seed": "bad"},
                    "CHILD": {"extends": "BASE", "seed": 2},
                },
                self.path,
            )


if __name__ == "__main__":
    unittest.main()

