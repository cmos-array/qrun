from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

try:
    from . import precheck
except ImportError:  # Direct discovery with sim_flow as the test root.
    import precheck


class PrecheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.hvl_top = Path(self.temp_dir.name) / "hvl"
        self.regress_dir = self.hvl_top / "regress"
        self.environ = {name: f"/{name.lower()}" for name in precheck.REQUIRED_ENV_VARS}
        self.environ["HVL_TOP_PATH"] = str(self.hvl_top)

    def run_main(self, environ: dict[str, str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.dict(os.environ, environ, clear=True),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            exit_code = precheck.main()
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def write_toml(self, relative_path: str, content: str) -> Path:
        path = self.regress_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_valid_environment_and_toml_pass(self) -> None:
        self.write_toml("run.toml", 'name = "smoke"\n')

        exit_code, stdout, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, 0)
        self.assertIn("validated 1 TOML file(s)", stdout)
        self.assertEqual(stderr, "")

    def test_missing_environment_variable_fails(self) -> None:
        del self.environ["UVM_HOME"]

        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_ENVIRONMENT_ERROR)
        self.assertIn("UVM_HOME", stderr)

    def test_empty_or_whitespace_environment_variables_fail(self) -> None:
        self.environ["VERDI_HOME"] = ""
        self.environ["NOVAS_HOME"] = "   "

        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_ENVIRONMENT_ERROR)
        self.assertIn("VERDI_HOME, NOVAS_HOME", stderr)

    def test_all_missing_environment_variables_are_reported(self) -> None:
        exit_code, _, stderr = self.run_main({})

        self.assertEqual(exit_code, precheck.EXIT_ENVIRONMENT_ERROR)
        for name in precheck.REQUIRED_ENV_VARS:
            self.assertIn(name, stderr)

    def test_missing_regress_directory_fails(self) -> None:
        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_DISCOVERY_ERROR)
        self.assertIn("does not exist", stderr)

    def test_regress_path_that_is_not_directory_fails(self) -> None:
        self.hvl_top.mkdir(parents=True)
        self.regress_dir.write_text("not a directory", encoding="utf-8")

        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_DISCOVERY_ERROR)
        self.assertIn("not a directory", stderr)

    def test_empty_regress_directory_fails(self) -> None:
        self.regress_dir.mkdir(parents=True)
        (self.regress_dir / "notes.txt").write_text("ignored", encoding="utf-8")

        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_DISCOVERY_ERROR)
        self.assertIn("no TOML files found", stderr)

    def test_nested_toml_files_are_discovered(self) -> None:
        self.write_toml("run/nested/test.toml", "enabled = true\n")

        exit_code, stdout, _ = self.run_main(self.environ)

        self.assertEqual(exit_code, 0)
        self.assertIn("validated 1 TOML file(s)", stdout)

    def test_invalid_toml_reports_file_and_location(self) -> None:
        path = self.write_toml("broken.toml", 'name = "unterminated\n')

        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_TOML_ERROR)
        self.assertIn(str(path.resolve()), stderr)
        self.assertRegex(stderr, r"line 1, column \d+")

    def test_all_invalid_toml_files_are_reported(self) -> None:
        first = self.write_toml("first.toml", "value = [1,, 2]\n")
        second = self.write_toml("nested/second.toml", "value = {\n")

        exit_code, _, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, precheck.EXIT_TOML_ERROR)
        self.assertIn(str(first.resolve()), stderr)
        self.assertIn(str(second.resolve()), stderr)
        self.assertIn("2 of 2 file(s)", stderr)

    def test_read_error_is_reported(self) -> None:
        path = self.write_toml("unreadable.toml", "valid = true\n")
        with patch.object(Path, "open", side_effect=PermissionError("access denied")):
            errors = precheck.validate_toml_files([path])

        self.assertEqual(len(errors), 1)
        self.assertIn("cannot read TOML file", errors[0])
        self.assertIn("access denied", errors[0])

    def test_environment_placeholder_remains_valid_toml(self) -> None:
        self.write_toml("placeholder.toml", 'path = "${UVM_HOME}/uvm_pkg.sv"\n')

        exit_code, stdout, stderr = self.run_main(self.environ)

        self.assertEqual(exit_code, 0)
        self.assertIn("validated 1 TOML file(s)", stdout)
        self.assertEqual(stderr, "")


if __name__ == "__main__":
    unittest.main()
