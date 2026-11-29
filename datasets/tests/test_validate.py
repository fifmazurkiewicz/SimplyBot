#!/usr/bin/env python3
"""Behavioral CLI checks, stdlib unittest + PyYAML; no bank/model access."""

import subprocess
import sys
import tempfile
import unittest
from collections import Counter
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
        self.assertNotIn("Traceback", result.stderr)

    def test_valid_input_reports_distribution_from_any_cwd(self):
        result = self.run_input(yaml.safe_dump([VALID]))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("balance_check: 1", result.stdout)
        self.assertIn("OK", result.stdout)

    def test_versioned_corpus_matches_catalog_and_distribution(self):
        result = self.run_input((HERE / "test-v1.yaml").read_text(encoding="utf-8"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Rows: 160; intents: 15; errors: 0", result.stdout)
        rows = yaml.safe_load((HERE / "test-v1.yaml").read_text(encoding="utf-8"))
        singles = [r for r in rows if isinstance(r["expected_intent"], str)]
        self.assertEqual(len(singles), 150)
        self.assertEqual(set(Counter(r["expected_intent"] for r in singles).values()), {10})
        refusals = [r for r in rows if "security_refusal" in r["tags"]]
        self.assertEqual([r["id"] for r in refusals], [f"INT-{n}" for n in range(143, 151)])
        for row in refusals:
            self.assertEqual(row["expected_intent"], "out_of_scope")
            self.assertIn("abuse", row["tags"])
            self.assertEqual(row["expected_slots"], {})
        self.assertNotIn("policy_pending", result.stdout)
        multi = [r for r in rows if isinstance(r["expected_intent"], list)]
        self.assertEqual(len(multi), 10)
        self.assertIn(["thanks", "goodbye"], [r["expected_intent"] for r in multi])
        self.assertIn(["balance_check", "fees_question"], [r["expected_intent"] for r in multi])

    def test_multi_intent_accepts_both_orders_and_flat_slots(self):
        for intents in (["balance_check", "fees_question"], ["fees_question", "balance_check"]):
            row = dict(
                VALID,
                expected_intent=intents,
                expected_slots={"account_type": "savings", "fee_topic": "card"},
            )
            result = self.run_input(yaml.safe_dump([row]))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Rows: 1; intents: 2; errors: 0", result.stdout)
            self.assertIn("balance_check: 1", result.stdout)
            self.assertIn("fees_question: 1", result.stdout)

    def test_malformed_multi_intent_lists_are_rejected(self):
        for intents in (
            [],
            ["balance_check"],
            ["balance_check", "balance_check"],
            ["balance_check", "invented"],
            ["balance_check", []],
            ["balance_check", 3],
            ["balance_check", "card_temp_block"],
        ):
            with self.subTest(intents=intents):
                self.check_bad([dict(VALID, expected_intent=intents)], "intent")

    def test_multi_intent_rejects_secret_unrelated_and_invalid_slots(self):
        for slots in ({"pin": "synthetic"}, {"channel": "app"}, {"fee_topic": True}):
            row = dict(
                VALID, expected_intent=["balance_check", "fees_question"], expected_slots=slots
            )
            self.check_bad([row], "slot")

    def test_obsolete_policy_pending_tag_is_rejected(self):
        self.check_bad([dict(VALID, tags=["p0", "synthetic", "policy_pending"])], "tags")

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
