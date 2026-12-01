"""Run G1 TOiPA scenarios against a live bot-core chat (knowledge client http).

Questions come from docs/eval/toipa-g1-scenarios.md (single source of truth).
Credentials come from ADMIN_LOGIN / ADMIN_PASSWORD in the environment and are
never printed. Each id gets a fresh conversation.

Usage:
    python scripts/toipa_g1_run.py 1 2 3 4 5 [--base http://127.0.0.1:8080] [--out FILE]
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "docs" / "eval" / "toipa-g1-scenarios.md"
ROW = re.compile(r"^\|\s*(\d+)\s*\|[^|]*\|\s*([^|]+?)\s*\|\s*(answer|clarify|abstain)\s*\|$")
FINAL_KEYS = ("intent", "route", "clarification_needed", "citations", "knowledge_answer")


def load_questions() -> dict[int, str]:
    rows = (ROW.match(line) for line in SCENARIOS.read_text(encoding="utf-8").splitlines())
    return {int(m.group(1)): m.group(2) for m in rows if m}


class Client:
    def __init__(self, base: str) -> None:
        if not base.startswith(("http://", "https://")):
            raise ValueError("--base must be an http(s) URL")
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf: str | None = None

    def post(self, path: str, body: dict[str, Any]) -> Any:
        headers = {"Content-Type": "application/json"}
        if self.csrf:
            headers["X-CSRF-Token"] = self.csrf
        data = json.dumps(body).encode()
        # Scheme validated in __init__ (http/https only).
        request = urllib.request.Request(self.base + path, data, headers, method="POST")  # noqa: S310
        return self.opener.open(request, timeout=120)

    def get(self, path: str) -> Any:
        # Scheme validated in __init__ (http/https only).
        request = urllib.request.Request(self.base + path, method="GET")  # noqa: S310
        return self.opener.open(request, timeout=120)

    def login(self, login: str, password: str) -> None:
        self.post("/v1/auth/login", {"login": login, "password": password}).read()
        self.csrf = next(c.value for c in self.jar if c.name == "sb_csrf")

    def ask(self, question: str) -> dict[str, Any]:
        conversation = json.load(self.post("/v1/conversations", {"channel": "text"}))
        path = f"/v1/conversations/{conversation['conversation_id']}/turns"
        sentences: list[str] = []
        final: dict[str, Any] = {}
        event = ""
        for raw in self.post(path, {"text": question}):
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                payload = json.loads(line[5:].strip())
                if event == "sentence":
                    sentences.append(payload.get("text", ""))
                elif event == "final":
                    final = payload
        result: dict[str, Any] = {"text": " ".join(sentences).strip()}
        result.update({key: final.get(key) for key in FINAL_KEYS})
        return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*", type=int)
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    parser.add_argument("--out", type=Path, default=Path("toipa-g1-results.json"))
    args = parser.parse_args()

    login = os.environ.get("ADMIN_LOGIN") or os.environ.get("BOT_CORE_ADMIN_LOGIN")
    password = os.environ.get("ADMIN_PASSWORD") or os.environ.get("BOT_CORE_ADMIN_PASSWORD")
    if not login or not password:
        print("Set ADMIN_LOGIN and ADMIN_PASSWORD in the environment.", file=sys.stderr)
        return 2

    questions = load_questions()
    ids = args.ids or sorted(questions)
    client = Client(args.base)
    client.login(login, password)
    results = []
    for scenario_id in ids:
        result = {"id": scenario_id, "question": questions[scenario_id]}
        result.update(client.ask(questions[scenario_id]))
        results.append(result)
        print(scenario_id, result["route"], f"citations={len(result['citations'] or [])}")
    args.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
