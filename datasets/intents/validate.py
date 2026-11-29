#!/usr/bin/env python3
"""Validate the curated YAML contract; never execute dataset content."""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

FIELDS = {"id", "text", "expected_intent", "expected_slots", "tags", "notes"}
SLOTS = {
    "login_problem": {"channel": {"app", "web"}},
    "access_blocked": {"failed_attempts": int},
    "card_lost_stolen": {"card_last4": "last4", "card_type": {"debit", "credit"}},
    "balance_check": {"account_type": {"personal", "savings", "business"}},
    "fees_question": {"fee_topic": {"atm", "card_replacement", "account", "transfer", "card"}},
    "suspicious_transaction": {"amount_pln": int, "date_hint": {"today", "yesterday"}},
    "repeat": {"repeat_style": {"slower"}},
}
TAGS = {
    "p0",
    "synthetic",
    "colloquial",
    "asr_no_diacritics",
    "asr_joined",
    "asr_truncated",
    "numbers_spoken",
    "boundary",
    "ambiguous",
    "clarification",
    "out_of_scope",
    "abuse",
    "security_refusal",
    "multi_intent",
}


class UniqueLoader(yaml.SafeLoader):
    """Reject silently overwritten mapping keys as malformed source data."""


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ValueError("mapping keys must be unique strings")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def validate(rows, catalog):
    errors = []
    counts = Counter()
    tags_count = Counter()
    seen = set()
    # Only explicit P0 detail headings count; examples and historical prose do not.
    intents = set(re.findall(r"^### `([a-z_]+)` — P0$", catalog, re.MULTILINE))
    if not intents:
        errors.append("catalog has no P0 annotation headings")
    if not isinstance(rows, list) or not rows:
        return [*errors, "dataset must be a non-empty list"], counts, tags_count
    for index, row in enumerate(rows, 1):
        prefix = f"row {index}"
        if not isinstance(row, dict) or set(row) != FIELDS:
            errors.append(f"{prefix}: expected exactly six schema fields")
            continue
        identifier = row["id"]
        if not isinstance(identifier, str) or not re.fullmatch(r"INT-[0-9]{3}", identifier):
            errors.append(f"{prefix}: invalid id (expected INT-NNN)")
        elif identifier in seen:
            errors.append(f"{prefix}: duplicate id {identifier}")
        else:
            seen.add(identifier)
        for key in ("text", "notes"):
            if not isinstance(row[key], str) or not row[key].strip():
                errors.append(f"{prefix}: {key} must be a non-empty string")
        value = row["expected_intent"]
        selected = [value] if isinstance(value, str) else value
        if (
            not isinstance(selected, list)
            or not selected
            or (isinstance(value, list) and len(selected) < 2)
            or any(not isinstance(item, str) or item not in intents for item in selected)
        ):
            errors.append(f"{prefix}: intent absent from P0 catalog or invalid intent list")
            selected = []
        elif len(selected) != len(set(selected)):
            errors.append(f"{prefix}: duplicate intent in list")
            selected = []
        else:
            counts.update(selected)
        slots = row["expected_slots"]
        if not isinstance(slots, dict):
            errors.append(f"{prefix}: expected_slots must be a mapping")
        else:
            allowed = {key: rule for item in selected for key, rule in SLOTS.get(item, {}).items()}
            for key, value in slots.items():
                if key not in allowed:
                    errors.append(f"{prefix}: slot not allowed for intent")
                    continue
                rule = allowed[key]
                valid = False
                if rule is int:
                    valid = type(value) is int and value > 0
                elif rule == "last4":
                    valid = isinstance(value, str) and re.fullmatch(r"[0-9]{4}", value)
                elif isinstance(rule, set):
                    valid = isinstance(value, str) and value in rule
                if not valid:
                    errors.append(f"{prefix}: invalid value/type for slot {key}")
        tags = row["tags"]
        if (
            not isinstance(tags, list)
            or not tags
            or any(not isinstance(t, str) or t not in TAGS for t in tags)
        ):
            errors.append(f"{prefix}: tags must be a non-empty list of known strings")
        elif len(tags) != len(set(tags)) or not {"p0", "synthetic"}.issubset(tags):
            errors.append(f"{prefix}: tags repeated or missing p0/synthetic")
        else:
            tags_count.update(tags)
    return errors, counts, tags_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    here = Path(__file__).resolve().parent
    parser.add_argument("dataset", nargs="?", type=Path, default=here / "test-v1.yaml")
    parser.add_argument("--intents", type=Path, default=here.parents[1] / "docs/intents.md")
    args = parser.parse_args()
    try:
        with args.dataset.open(encoding="utf-8") as stream:
            # UniqueLoader inherits SafeLoader and only adds duplicate-key rejection.
            rows = yaml.load(stream, Loader=UniqueLoader)  # noqa: S506
        catalog = args.intents.read_text(encoding="utf-8")
        errors, counts, tags = validate(rows, catalog)
    except (OSError, UnicodeError, yaml.YAMLError, ValueError, RecursionError):
        # Do not echo arbitrary input text, private paths or secrets on parse failure.
        print(
            "ERROR: cannot read input or invalid YAML (including duplicate keys)", file=sys.stderr
        )
        return 1
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    row_count = len(rows) if isinstance(rows, list) else 0
    print(f"Rows: {row_count}; intents: {len(counts)}; errors: {len(errors)}")
    for name, count in sorted(counts.items()):
        print(f"  {name}: {count}")
    print("Tags (overlapping):")
    for name, count in sorted(tags.items()):
        print(f"  {name}: {count}")
    if not errors:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
