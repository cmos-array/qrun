from __future__ import annotations

import unittest
from pathlib import Path

from sim_flow.config_loader import split_reference
from sim_flow.errors import ConfigError


class ReferenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path("config.toml")

    def test_reference_adds_toml_suffix(self) -> None:
        reference = split_reference(
            "demo.sim::DEFAULT",
            file=self.path,
            table="case",
            field="sim_grp_opts",
        )
        self.assertEqual(reference.filename, "demo.sim.toml")
        self.assertEqual(reference.table, "DEFAULT")

    def test_invalid_reference_forms_fail(self) -> None:
        for value in ("demo", "demo::", "::DEFAULT", "a::b::c"):
            with self.subTest(value=value), self.assertRaises(ConfigError):
                split_reference(
                    value,
                    file=self.path,
                    table="case",
                    field="sim_grp_opts",
                )


if __name__ == "__main__":
    unittest.main()

