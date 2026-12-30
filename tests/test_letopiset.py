import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DocsLauncherTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.viewer = self.directory / "test reader"
        self.viewer.write_text('#!/bin/sh\npwd\nprintf "%s\\n" "$@"\nexit 23\n')
        self.viewer.chmod(0o700)

    def launch(self, *args, relative=False):
        return subprocess.run(
            ["bash", "ops/letopiset.sh" if relative else ROOT / "ops/letopiset.sh", *args],
            cwd=ROOT if relative else self.directory,
            env={**os.environ, "LETOPISET_BIN": str(self.viewer), "CDPATH": str(self.directory)},
            text=True, capture_output=True, timeout=5,
        )

    def test_relative_npm_entrypoint_ignores_shell_directory_search_path(self):
        (self.directory / "ops").mkdir()
        result = self.launch("--print-config", relative=True)
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(ROOT), "open", ".", "--print-config"])

    def test_binds_checkout_and_preserves_viewer_failure(self):
        for options in [(), ("--port", "5097", "--print-config")]:
            with self.subTest(options=options):
                result = self.launch(*options)
                self.assertEqual(result.returncode, 23, result.stderr)
                self.assertEqual(result.stdout.splitlines(), [str(ROOT), "open", ".", *options])

    def test_rejects_non_reader_actions_before_invocation(self):
        for options in [("..",), ("--install-shim",), ("--install-skills",),
                        ("--force",), ("--port",), ("--port", "--install-shim")]:
            with self.subTest(options=options):
                result = self.launch(*options)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_missing_optional_tool_does_not_require_installation(self):
        self.viewer = self.directory / "absent"
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("LETOPISET_BIN", result.stderr)
