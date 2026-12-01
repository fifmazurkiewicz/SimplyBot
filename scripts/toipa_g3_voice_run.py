"""Run G1 TOiPA scenarios through the Track A voice gateway (G3).

Same questions as scripts/toipa_g1_run.py (docs/eval/toipa-g1-scenarios.md), but
each id goes through the WebSocket `/v1/voice/ws` as a `channel=voice` call.
With `VOICE_GATEWAY_STT_BACKEND=stub` the audio frame is the UTF-8 question, so
the transcript equals the question and the result isolates the voice path in
bot-core (voice prompt, short answers) from ASR errors.

The WS `final` frame carries no citations (docs/voice-gateway.md), so they are
read afterwards from the admin conversation view. Credentials come from
ADMIN_LOGIN / ADMIN_PASSWORD and are never printed.

Usage:
    python scripts/toipa_g3_voice_run.py [ids...] [--base http://127.0.0.1:8080]
        [--ws ws://127.0.0.1:8002/v1/voice/ws] [--origin http://127.0.0.1:5173] [--out FILE]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from toipa_g1_run import Client, load_questions
from websockets.sync.client import connect

TIMEOUT_S = 120


def ask_voice(client: Client, ws_url: str, origin: str, question: str) -> dict[str, Any]:
    cookie = "; ".join(f"{c.name}={c.value}" for c in client.jar)
    result: dict[str, Any] = {"transcript": None, "filler": None, "sentences": [], "final": {}}
    with connect(
        ws_url, origin=origin, additional_headers={"Cookie": cookie}, open_timeout=30
    ) as ws:
        ws.send(json.dumps({"type": "start", "csrf_token": client.csrf}))
        conversation_id = None
        greeted = False
        while True:
            frame = ws.recv(timeout=TIMEOUT_S)
            if isinstance(frame, bytes):  # stub TTS audio — tekst jest w ramce tekstowej
                if conversation_id and not greeted:
                    greeted = True
                    ws.send(question.encode("utf-8"))
                    ws.send(json.dumps({"type": "end_of_speech"}))
                continue
            message = json.loads(frame)
            kind = message.get("type")
            if kind == "ready":
                conversation_id = message["conversation_id"]
            elif kind == "error":
                raise RuntimeError(f"gateway error: {message.get('code')}")
            elif kind == "transcript":
                result["transcript"] = message.get("text")
            elif kind == "filler" and greeted:
                result["filler"] = message.get("text")
            elif kind == "sentence" and greeted:
                result["sentences"].append(message.get("text", ""))
            elif kind == "final":
                result["final"] = {k: v for k, v in message.items() if k != "type"}
                ws.send(json.dumps({"type": "end"}))
                break
    detail = json.load(client.get(f"/v1/admin/conversations/{conversation_id}"))
    bot_turns = [t for t in detail.get("turns", []) if t.get("role") != "user"]
    result["conversation_id"] = conversation_id
    result["channel"] = detail.get("channel")
    result["text"] = " ".join(result.pop("sentences")).strip()
    result["citations"] = (bot_turns[-1].get("citations") if bot_turns else None) or []
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*", type=int)
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    parser.add_argument("--ws", default="ws://127.0.0.1:8002/v1/voice/ws")
    parser.add_argument("--origin", default="http://127.0.0.1:5173")
    parser.add_argument("--out", type=Path, default=Path("toipa-g3-voice-results.json"))
    args = parser.parse_args()
    if not args.ws.startswith(("ws://", "wss://")):
        parser.error("--ws must be a ws(s) URL")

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
        result.update(ask_voice(client, args.ws, args.origin, questions[scenario_id]))
        results.append(result)
        final = result["final"]
        print(scenario_id, final.get("route"), f"citations={len(result['citations'])}")
    args.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
