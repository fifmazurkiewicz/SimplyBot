#!/usr/bin/env python3
"""Behavioral CLI checks, stdlib unittest + PyYAML; no bank/model access."""

import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1] / "intents"
VALID = {
    "id": "INT-001",
    "text": "Ile mam na koncie?",
    "expected_intent": "balance_check",
    "expected_slots": {},
    "tags": ["p0", "synthetic"],
    "notes": "Synthetic CLI fixture.",
}


class ValidatorCLI(unittest.TestCase):
    def run_input(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.yaml"
            path.write_text(content, encoding="utf-8")
            # Fixed interpreter and validator path, no shell or user-selected executable.
            return subprocess.run(  # noqa: S603
                [sys.executable, str(HERE / "validate.py"), str(path)],
                capture_output=True,
                text=True,
                cwd=tmp,
                check=False,
            )

    def check_bad(self, rows, reason):
        result = self.run_input(yaml.safe_dump(rows))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(reason, result.stderr)

    def test_valid_input_reports_distribution_from_any_cwd(self):
        result = self.run_input(yaml.safe_dump([VALID]))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("balance_check: 1", result.stdout)
        self.assertIn("OK", result.stdout)

    def test_versioned_corpus_matches_catalog_and_distribution(self):
        result = self.run_input((HERE / "test-v1.yaml").read_text(encoding="utf-8"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Rows: 150; intents: 15; errors: 0", result.stdout)
        for intent in (
            "login_problem",
            "password_reset",
            "access_blocked",
            "card_lost_stolen",
            "balance_check",
            "fees_question",
            "fraud_report",
            "suspicious_transaction",
            "human_agent",
            "greeting",
            "goodbye",
            "thanks",
            "repeat",
            "unclear",
            "out_of_scope",
        ):
            self.assertIn(f"  {intent}: 10\n", result.stdout)
        self.assertIn("  policy_pending: 8\n", result.stdout)

    def test_duplicate_ids_are_rejected(self):
        self.check_bad([VALID, VALID], "duplicate id")

    def test_unknown_intent_is_rejected(self):
        row = dict(VALID, expected_intent="invented_intent")
        self.check_bad([row], "intent absent")

    def test_missing_extra_fields_and_empty_root_are_rejected(self):
        missing = deepcopy(VALID)
        del missing["notes"]
        self.check_bad([missing], "six schema fields")
        self.check_bad([dict(VALID, extra=True)], "six schema fields")
        for root in ([], {}, None):
            with self.subTest(root=root):
                self.check_bad(root, "non-empty list")

    def test_invalid_field_types_do_not_crash(self):
        for field, value in (
            ("id", []),
            ("text", 42),
            ("notes", " "),
            ("expected_intent", []),
            ("expected_slots", []),
            ("tags", [{}]),
            ("tags", ["p0", "p0"]),
        ):
            with self.subTest(field=field, value=value):
                result = self.run_input(yaml.safe_dump([dict(VALID, **{field: value})]))
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("Traceback", result.stderr)

    def test_secret_slots_and_wrong_slot_types_are_rejected(self):
        self.check_bad([dict(VALID, expected_slots={"pin": "synthetic"})], "slot not allowed")
        for value in (True, 0, -1, "3", [], {}):
            with self.subTest(value=value):
                row = dict(
                    VALID,
                    expected_intent="access_blocked",
                    expected_slots={"failed_attempts": value},
                )
                self.check_bad([row], "invalid value/type")

    def test_leading_zero_card_suffix_is_preserved_as_text(self):
        row = dict(VALID, expected_intent="card_lost_stolen", expected_slots={"card_last4": "0012"})
        result = self.run_input(yaml.safe_dump([row]))
        self.assertEqual(result.returncode, 0, result.stderr)
        for value in (12, "123", "12345", "１２３４"):
            with self.subTest(value=value):
                self.check_bad(
                    [dict(row, expected_slots={"card_last4": value})], "invalid value/type"
                )

    def test_malformed_duplicate_and_unsafe_yaml_are_rejected_without_echo(self):
        for content in (
            "[broken",
            "- id: first\n  id: second\n",
            "!!python/object/apply:os.system ['echo UNSAFE_SENTINEL']",
        ):
            with self.subTest(content=content):
                result = self.run_input(content)
                self.assertEqual(result.returncode, 1)
                self.assertIn("invalid YAML", result.stderr)
                self.assertNotIn("UNSAFE_SENTINEL", result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
