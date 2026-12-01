"""Run with uv run python scripts/toipa_g1_chat_smoke.py [--offline]."""

import argparse
import json
import os
import re
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

EVAL = Path(__file__).resolve().parents[1] / "docs/eval"
MARKDOWN = EVAL / "toipa-g1-scenarios.md"
OUTPUT = EVAL / "toipa-g1-matrix-simplybot-script.json"
ROW = re.compile(r"^\|\s*(\d+)\s*\|[^|]*\|([^|]*)\|\s*(answer|clarify|abstain)\s*\|$")


def scenarios():
    if MARKDOWN.exists():
        rows = [
            {"id": int(m[1]), "question": m[2].strip(), "expected": m[3]}
            for line in MARKDOWN.read_text(encoding="utf-8").splitlines()
            if (m := ROW.fullmatch(line.strip()))
        ]
    else:
        rows = json.loads((EVAL / "toipa-g1-scenarios.tmp.json").read_text(encoding="utf-8"))
    if sorted(row["id"] for row in rows) != list(range(1, 11)) or not all(
        row["question"].strip() for row in rows
    ):
        raise ValueError("G1 requires ten questions with unique IDs 1–10")
    return rows


def turn(client, question):
    created = client.post("/v1/conversations", json={"channel": "text"}).raise_for_status()
    path = f"/v1/conversations/{created.json()['conversation_id']}/turns"
    sentences = []
    event = ""
    with client.stream("POST", path, json={"text": question}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
                if event == "sentence":
                    sentences.append(data["text"])
                elif event == "final":
                    return {
                        "text": " ".join(sentences),
                        "route": data["route"],
                        "citations": data["citations"],
                    }
    raise RuntimeError("Incomplete turn: missing final SSE event")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="local bot-core with stub/fake")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    rows = scenarios()
    with ExitStack() as stack:
        if args.offline:
            from bot_core.config import Settings
            from bot_core.main import create_app
            from fastapi.testclient import TestClient

            directory = stack.enter_context(TemporaryDirectory())
            login, password = "g1-smoke", "synthetic-g1-smoke"
            settings = Settings(
                _env_file=None,
                environment="test",
                classifier_backend="stub",
                knowledge_client="fake",
                accounts_db_path=f"{directory}/accounts.sqlite",
                admin_login=login,
                admin_password=password,
                sentry_dsn="",
                langfuse_public_key="",
                langfuse_secret_key="",
                mock_bank_url="",
                openrouter_api_key="",
            )
            client = stack.enter_context(TestClient(create_app(settings=settings)))
        else:
            login = os.getenv("ADMIN_LOGIN") or os.getenv("BOT_CORE_ADMIN_LOGIN")
            password = os.getenv("ADMIN_PASSWORD") or os.getenv("BOT_CORE_ADMIN_PASSWORD")
            if not login or not password:
                parser.error("Set ADMIN_LOGIN and ADMIN_PASSWORD locally or use --offline")
            client = stack.enter_context(
                httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=120, trust_env=False)
            )
        client.post(
            "/v1/auth/login", json={"login": login, "password": password}
        ).raise_for_status()
        client.headers["X-CSRF-Token"] = client.cookies["sb_csrf"]
        for row in rows:
            row.update(turn(client, row["question"]))
    report = {"mode": "offline-stub-fake" if args.offline else "local-http", "results": rows}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
