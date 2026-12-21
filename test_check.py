"""Black-box tests, including the process exit status and both output streams."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent
PASS = ROOT / "examples/pass.json"
FAIL = ROOT / "examples/fail.json"


class CheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.marker = "probe-" + secrets.token_hex(8)
        self.file = Path(temp.name) / self.marker
        self.config = json.loads(PASS.read_bytes())

    def run_cli(self, *args, status=1):
        result = subprocess.run(
            [sys.executable, "-I", "-B", ROOT / "check.py", *args],
            capture_output=True, timeout=5,
        )
        self.assertEqual(result.returncode, status)
        for stream in (result.stdout, result.stderr):
            self.assertNotIn(self.marker.encode(), stream)
            self.assertNotIn(bytes(self.file), stream)
            self.assertNotIn(b"Traceback", stream)
        self.assertEqual(result.stdout.splitlines(), [] if status else [b"OK"])
        return result.stderr.decode("ascii").splitlines()

    def check_data(self, data, status=1):
        self.file.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        return self.run_cli(self.file, status=status)

    def test_examples(self):
        self.assertEqual(self.run_cli(PASS, status=0), [])
        self.assertEqual(self.run_cli(FAIL), [
            "UNSAFE_DEFAULT $.defaults.read_only",
            "DUPLICATE_CHAT $.departments[1].chat",
            "UNKNOWN_DEPARTMENT $.agents[0].department",
            "MISSING $.agents[1].department",
        ])

    def test_documented_false_positive_and_rename(self):
        self.file = self.file.with_name(self.marker + " équipe.json")
        department = self.config["departments"][0]
        agents = self.config["agents"]
        department["id"] = "token-counter"
        for agent in agents:
            agent["department"] = "token-counter"

        self.assertEqual(self.check_data(self.config), ["POSSIBLE_SECRET $"])

        department["id"] = "usage-counter"
        for agent in agents:
            agent["department"] = "usage-counter"

        self.assertEqual(self.check_data(self.config, status=0), [])

    def test_readme_language_links(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for language, heading in (("English", "Quickstart"), ("Deutsch", "Kurzstart")):
            with self.subTest(language=language):
                self.assertIn(f"## {heading}", readme.splitlines())
                self.assertIn(f"[{language} · {heading}](#{heading.lower()})", readme)

    def test_many_agents_can_share_a_department(self):
        self.config["agents"][1]["department"] = "lilac"
        self.config["agents"][1]["id"] = self.marker
        self.assertEqual(self.check_data(self.config, 0), [])

    def test_wrong_root_and_missing_sections(self):
        self.assertEqual(self.check_data([]), ["EXPECTED_OBJECT $"])
        self.assertEqual(self.check_data({}), [
            "MISSING $.defaults", "MISSING $.departments", "MISSING $.agents",
        ])

    def test_wrong_section_types(self):
        self.assertEqual(self.check_data(dict(defaults=None, departments={}, agents=[])), [
            "EXPECTED_OBJECT $.defaults", "EXPECTED_NONEMPTY_ARRAY $.departments",
            "EXPECTED_NONEMPTY_ARRAY $.agents",
        ])

    def test_boolean_types_are_strict(self):
        for value in (1, 0, "true", None, [], {}):
            self.config["defaults"]["read_only"] = value
            self.assertEqual(self.check_data(self.config), ["EXPECTED_BOOLEAN $.defaults.read_only"])

    def test_approval_and_absent_default(self):
        self.config["defaults"] = {"require_approval": False}
        self.assertEqual(self.check_data(self.config), [
            "MISSING $.defaults.read_only", "UNSAFE_DEFAULT $.defaults.require_approval",
        ])

    def test_duplicate_ids_in_each_group(self):
        for group in ("departments", "agents"):
            self.config[group][1]["id"] = self.config[group][0]["id"]
        errors = self.check_data(self.config)
        self.assertIn("DUPLICATE_ID $.departments[1].id", errors)
        self.assertIn("DUPLICATE_ID $.agents[1].id", errors)

    def test_row_types_and_formats(self):
        self.config["departments"][0]["chat"] = " #desk"
        self.config["agents"] = [[], {"id": "Upper", "department": {}}]
        self.assertEqual(self.check_data(self.config), [
            "INVALID_CHAT $.departments[0].chat", "EXPECTED_OBJECT $.agents[0]",
            "INVALID_ID $.agents[1].id", "EXPECTED_STRING $.agents[1].department",
        ])

    def test_unknown_key_and_reference_are_redacted(self):
        row = self.config["agents"][0]
        row[self.marker + "\n"] = self.marker
        row["department"] = self.marker
        self.assertEqual(self.check_data(self.config), [
            "UNKNOWN_FIELD $.agents[0]", "UNKNOWN_DEPARTMENT $.agents[0].department",
        ])

    def test_suspect_nested_field(self):
        self.config["extra"] = [{"api-Key": self.marker}]
        self.assertEqual(self.check_data(self.config), ["POSSIBLE_SECRET $", "UNKNOWN_FIELD $"])

    def test_suspect_literals_in_known_fields(self):
        for value in ("Bearer " + self.marker, "token=" + self.marker):
            self.config["agents"][0]["id"] = value
            self.assertEqual(self.check_data(self.config), [
                "POSSIBLE_SECRET $", "INVALID_ID $.agents[0].id",
            ])

    def test_suspect_literal_with_valid_id_syntax(self):
        self.config["agents"][0]["id"] = "a" + secrets.token_hex(15)
        self.assertEqual(self.check_data(self.config), ["POSSIBLE_SECRET $"])

    def test_strict_json(self):
        for raw in (b"", b"\xff", b"\xef\xbb\xbf{}", b"{} {}", b'{"a":1,}',
                    b'{"x":{"a":1,"\\u0061":2}}', b'{"\\ud800":0}', b'"\\udfff"',
                    b"NaN", b"Infinity", b"-Infinity", b"[" * 1500 + b"]" * 1500,
                    b'{"' + self.marker.encode() + b'":bad}'):
            self.assertEqual(self.check_data(raw), ["INVALID_JSON"])

    def test_size_and_depth(self):
        self.assertEqual(self.check_data(b" " * 1_048_577), ["TOO_LARGE"])
        self.assertEqual(self.check_data(b"[" * 33 + b"0" + b"]" * 33), ["INVALID_JSON"])

    def test_diagnostic_limit(self):
        self.config["agents"] = [None] * 25
        errors = self.check_data(self.config)
        self.assertEqual(len(errors), 21)
        self.assertEqual(errors[-1], "MORE_ERRORS")

    def test_missing_and_directory(self):
        for path in (self.file, self.file.parent):
            self.assertEqual(self.run_cli(path, status=2), ["FILE_ERROR"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "named FIFO creation requires os.mkfifo")
    def test_named_fifo_is_rejected_without_a_writer(self):
        os.mkfifo(self.file)
        self.assertEqual(self.run_cli(self.file, status=2), ["FILE_ERROR"])

    def test_usage(self):
        for args in ([], ["--" + self.marker], [self.file, self.marker]):
            self.assertEqual(self.run_cli(*args, status=2), ["Usage: python3 check.py FILE"])


if __name__ == "__main__":
    unittest.main()
