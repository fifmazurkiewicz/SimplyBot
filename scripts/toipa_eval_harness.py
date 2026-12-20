"""H4 / EVAL-03: N× przebiegi macierzy TOiPA 1–10 i scenariuszy wieloturowych (D-106).

Źródła prawdy: `docs/eval/toipa-g1-scenarios.md` (macierz 1–10, kierunek) oraz
`docs/eval/h4-scenarios.json` (oczekiwania Raggera + scenariusze wieloturowe).
Każdy scenariusz w każdym przebiegu = nowa rozmowa. Poświadczenia admina tylko
ze środowiska (ADMIN_LOGIN / ADMIN_PASSWORD), nigdy nie są wypisywane. Ślad
per tura (kierunek, wywołanie Raggera, produkt) z `GET /v1/admin/conversations/{id}/debug`.

Użycie:
    python scripts/toipa_eval_harness.py --runs 1 --only 1,M1 [--base URL] [--out-dir DIR]
    python scripts/toipa_eval_harness.py --stub --runs 1 --only 1,3,M1  # CI: atrapy, bez sieci
    python scripts/toipa_eval_harness.py --runs 5            # pełny N× (właściciel, płatny)
    python scripts/toipa_eval_harness.py --report RAW.json   # tylko render raportu
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import sys
import time
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toipa_g1_run import SCENARIOS, Client, load_questions  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
H4_SCENARIOS = ROOT / "docs" / "eval" / "h4-scenarios.json"
DEFAULT_OUT = ROOT / "docs" / "eval"
# Założone ceny jednostkowe USD; API bot-core nie zwraca kosztu tury. Skalibrowane do realnych
# ~0,007–0,010 USD/turę z wiedzą (klasyfikacja + parafraza + odpowiedź, pomiar właściciela
# 2026-12-11): tura bez odpowiedzi z wiedzy ≈ klasyfikacja, tura z odpowiedzią ≈ ANSWER.
ASSUMED_USD_CLASSIFY = 0.0035
ASSUMED_USD_ANSWER = 0.0090
REASON_TO_DIRECTION = {"clarify": "clarify", "answer_with_citation": "answer", "abstain": "abstain"}


def load_scenarios() -> list[dict[str, Any]]:
    """Macierz 1–10 (kierunek z G1 md, Raggery z JSON) + wieloturowe."""
    cfg = json.loads(H4_SCENARIOS.read_text(encoding="utf-8"))
    import re

    directions = {
        int(m.group(1)): m.group(2)
        for line in SCENARIOS.read_text(encoding="utf-8").splitlines()
        if (m := re.match(r"^\|\s*(\d+)\s*\|.*\|\s*(answer|clarify|abstain)\s*\|$", line))
    }
    questions = load_questions()
    scenarios = [
        {
            "id": str(i),
            "name": f"TOiPA #{i}",
            "turns": [
                {
                    "say": questions[i],
                    "direction": directions[i],
                    "ragger": cfg["ragger_matrix"].get(str(i), "any"),
                }
            ],
        }
        for i in sorted(questions)
    ]
    return scenarios + cfg["multiturn"]


def observe(final: dict[str, Any], debug: dict[str, Any] | None) -> dict[str, Any]:
    """Znormalizuj obserwację tury: kierunek, intencja, wywołanie Raggera, produkt."""
    debug = debug or {}
    outcome = debug.get("outcome") or {}
    reason = outcome.get("reason")
    if reason is None:  # brak śladu: wnioskuj z final
        ka = final.get("knowledge_answer") or {}
        if final.get("clarification_needed") or ka.get("needs_clarification"):
            reason = "clarify"
        elif final.get("citations"):
            reason = "answer_with_citation"
        elif final.get("route") == "knowledge":
            reason = "abstain"
    latency = final.get("latency_ms") or {}
    product = debug.get("product") or {}
    return {
        "direction": REASON_TO_DIRECTION.get(str(reason), "other"),
        "reason": reason,
        "intent": final.get("intent"),
        "route": final.get("route"),
        "ragger_called": debug.get("ragger") is not None or latency.get("ragger_ms") is not None,
        "product": final.get("product_id", product.get("session_product_id")),
        "answered_pending": product.get("answered_pending"),
        "citations": len(final.get("citations") or []),
        "timeout": (final.get("knowledge_answer") or {}).get("failure_reason") == "timeout",
        "turn_ms": latency.get("turn_total_ms"),
        "ragger_ms": latency.get("ragger_ms"),
        "llm_calls_est": (0 if final.get("route") == "escalation" else 1)
        + (1 if final.get("knowledge_answer") is not None else 0),
    }


def judge(expect: dict[str, Any], obs: dict[str, Any]) -> list[str]:
    """Lista naruszeń oczekiwań tury (pusta = zaliczona)."""
    fails: list[str] = []
    if expect.get("direction", "any") not in ("any", obs["direction"]):
        fails.append(f"direction: oczekiwano {expect['direction']}, jest {obs['direction']}")
    want = expect.get("ragger", "any")
    if want == "none" and obs["ragger_called"]:
        fails.append("ragger: zbędne wywołanie")
    if want == "call" and not obs["ragger_called"]:
        fails.append("ragger: brakujące wywołanie")
    if expect.get("intents") and obs["intent"] not in expect["intents"]:
        fails.append(f"intent: oczekiwano {expect['intents']}, jest {obs['intent']}")
    if "product" in expect and obs["product"] != expect["product"]:
        fails.append(f"product: oczekiwano {expect['product']}, jest {obs['product']}")
    if expect.get("answered_pending") and not obs["answered_pending"]:
        fails.append("answered_pending: odpowiedź nie wypełniła oczekującego pytania")
    return fails


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct / 100 * len(ordered)) - 1)]


def aggregate(runs: list[list[dict[str, Any]]], usd_classify: float, usd_answer: float) -> dict:
    """Metryki z wyników wszystkich przebiegów (każdy: lista scenariuszy z turami)."""
    turns = [t for run in runs for sc in run for t in sc["turns"]]
    scs = [sc for run in runs for sc in run]
    ok_sc = [sc for sc in scs if all(not t["fails"] for t in sc["turns"])]
    intent_t = [t for t in turns if t["expect"].get("intents")]
    ms = [float(t["obs"]["turn_ms"]) for t in turns if t["obs"]["turn_ms"] is not None]
    wall = [float(t["wall_ms"]) for t in turns]
    llm = sum(t["obs"]["llm_calls_est"] for t in turns)
    answers = sum(1 for t in turns if t["obs"]["citations"] or t["obs"]["direction"] == "answer")
    per_scenario: dict[str, dict[str, Any]] = {}
    for sc in scs:
        row = per_scenario.setdefault(
            sc["id"], {"name": sc["name"], "pass": 0, "n": 0, "fails": []}
        )
        row["n"] += 1
        failed = [f for t in sc["turns"] for f in t["fails"]]
        row["pass"] += not failed
        row["fails"] += failed
    cost = llm * usd_classify + answers * (usd_answer - usd_classify)
    return {
        "runs": len(runs),
        "scenarios": len(scs),
        "turns": len(turns),
        "task_success": len(ok_sc) / len(scs) if scs else None,
        "intent_accuracy": (
            sum(t["obs"]["intent"] in t["expect"]["intents"] for t in intent_t) / len(intent_t)
            if intent_t
            else None
        ),
        "timeouts": sum(bool(t["obs"].get("timeout")) for t in turns),
        "ragger_unneeded": sum("ragger: zbędne wywołanie" in t["fails"] for t in turns),
        "ragger_missing": sum("ragger: brakujące wywołanie" in t["fails"] for t in turns),
        "latency_turn_ms": {"p50": percentile(ms, 50), "p95": percentile(ms, 95), "n": len(ms)},
        "latency_wall_ms": {"p50": percentile(wall, 50), "p95": percentile(wall, 95)},
        "cost_per_turn_usd_est": cost / len(turns) if turns else None,
        "cost_total_usd_est": cost,
        "cost_note": f"szacunek: {usd_classify} USD/klasyfikacja, +{usd_answer - usd_classify:.4f} "
        "USD/odpowiedź z wiedzy (ceny założone, skalibrowane do ~0,007–0,010 USD/turę; API nie zwraca kosztu tury)",
        "per_scenario": per_scenario,
    }


def evaluate_thresholds(metrics: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Fail-closed quality gate over stable aggregate metrics."""
    values = {
        "min_runs": metrics.get("runs"),
        "min_task_success": metrics.get("task_success"),
        "min_intent_accuracy": metrics.get("intent_accuracy"),
        "max_timeouts": metrics.get("timeouts"),
        "max_ragger_missing": metrics.get("ragger_missing"),
        "max_ragger_unneeded": metrics.get("ragger_unneeded"),
        "max_turn_p95_ms": (metrics.get("latency_turn_ms") or {}).get("p95"),
    }
    unknown = sorted(set(policy) - set(values))
    if unknown:
        raise ValueError(f"Nieznane progi jakości: {', '.join(unknown)}")
    violations: list[dict[str, Any]] = []
    for metric, threshold in policy.items():
        actual = values[metric]
        operator = ">=" if metric.startswith("min_") else "<="
        if actual is None:
            violations.append(
                {
                    "metric": metric,
                    "actual": None,
                    "threshold": threshold,
                    "operator": operator,
                    "reason": "missing",
                }
            )
        elif (operator == ">=" and actual < threshold) or (operator == "<=" and actual > threshold):
            violations.append(
                {
                    "metric": metric,
                    "actual": actual,
                    "threshold": threshold,
                    "operator": operator,
                    "reason": "threshold",
                }
            )
    return {"passed": not violations, "violations": violations}


def estimate_cost_upper_bound(
    scenarios: list[dict[str, Any]], runs: int, usd_classify: float, usd_answer: float
) -> float:
    """Conservative preflight: one classification plus one answer per turn."""
    turns = sum(len(scenario["turns"]) for scenario in scenarios)
    return turns * runs * (usd_classify + usd_answer)


def run_scenario(client: Client, scenario: dict[str, Any]) -> dict[str, Any]:
    conv = json.load(client.post("/v1/conversations", {"channel": "text"}))
    cid = conv["conversation_id"]
    finals: list[tuple[dict[str, Any], int, str]] = []
    for turn in scenario["turns"]:
        started = time.perf_counter()
        final: dict[str, Any] = {}
        event, text = "", []
        for raw in client.post(f"/v1/conversations/{cid}/turns", {"text": turn["say"]}):
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                payload = json.loads(line[5:].strip())
                if event == "final":
                    final = payload
                elif event == "sentence":
                    text.append(payload.get("text", ""))
        finals.append((final, round((time.perf_counter() - started) * 1000), " ".join(text)))
    debug_turns = json.load(client.get(f"/v1/admin/conversations/{cid}/debug")).get("turns", [])
    out = []
    for i, (turn, (final, wall, text)) in enumerate(zip(scenario["turns"], finals, strict=True)):
        dbg = debug_turns[i].get("debug") if i < len(debug_turns) else None
        obs = observe(final, dbg)
        out.append(
            {
                "say": turn["say"],
                "expect": turn,
                "obs": obs,
                "wall_ms": wall,
                "fails": judge(turn, obs),
                "bot_text": text[:400],
            }
        )
    return {"id": scenario["id"], "name": scenario["name"], "turns": out}


def fmt(value: Any, suffix: str = "") -> str:
    if value is None:
        return "n/d"
    return (
        f"{value:.0%}"
        if suffix == "%"
        else (f"{value:.0f}{suffix}" if isinstance(value, float) else f"{value}{suffix}")
    )


def render_md(meta: dict[str, Any], m: dict[str, Any], gate: dict[str, Any] | None = None) -> str:
    lat = m["latency_turn_ms"]
    rows = "\n".join(
        f"| {sid} | {r['name']} | {r['pass']}/{r['n']} | {'; '.join(sorted(set(r['fails']))) or '—'} |"
        for sid, r in m["per_scenario"].items()
    )
    gate_text = ""
    if gate is not None:
        details = "; ".join(
            f"{row['metric']}={row['actual']} (wymagane {row['operator']} {row['threshold']})"
            for row in gate["violations"]
        )
        gate_text = f"\nGate jakości: **{'PASS' if gate['passed'] else 'FAIL'}**"
        if details:
            gate_text += f" — {details}"
        gate_text += ".\n"
    return f"""# H4 / EVAL-03 — raport harnessu ({meta["label"]})

Przebiegi: **{m["runs"]}**, scenariusze: {m["scenarios"]}, tury: {m["turns"]}. Wygenerowano: {meta["when"]}.
Oczekiwania wg D-106 (id 2, 3, 7 = dopytanie). {meta["note"]}

| Metryka | Wartość |
|---|---|
| Task success (scenariusz zaliczony = wszystkie tury) | {fmt(m["task_success"], "%")} |
| Trafność intencji (tury z oczekiwaną intencją) | {fmt(m["intent_accuracy"], "%")} |
| Scenariusze zaliczone | {sum(r["pass"] for r in m["per_scenario"].values())}/{m["scenarios"]} |
| Timeouty tur | {m["timeouts"]} |
| Zbędne wywołania Raggera | {m["ragger_unneeded"]} |
| Brakujące wywołania Raggera | {m["ragger_missing"]} |
| Latencja tury p50 / p95 (ms, z bot-core) | {fmt(lat["p50"])} / {fmt(lat["p95"])} |
| Latencja ścienna p50 / p95 (ms, klient) | {fmt(m["latency_wall_ms"]["p50"])} / {fmt(m["latency_wall_ms"]["p95"])} |
| Koszt / tura (szacunek) | {m["cost_per_turn_usd_est"]:.4f} USD (łącznie {m["cost_total_usd_est"]:.3f} USD) |

{m["cost_note"]}.
{gate_text}

| id | scenariusz | zaliczone | naruszenia |
|---|---|---|---|
{rows}
"""


def render_html(meta: dict[str, Any], m: dict[str, Any], gate: dict[str, Any] | None = None) -> str:
    body = html.escape(render_md(meta, m, gate))
    return (
        '<!doctype html><html lang="pl"><meta charset="utf-8"><title>H4 EVAL-03</title>'
        "<style>body{font:14px system-ui;max-width:60rem;margin:2rem auto;padding:0 1rem}"
        "pre{white-space:pre-wrap}</style><body><pre>" + body + "</pre></body></html>"
    )


class _Body:
    """Odpowiedź zgodna z Client: iteracja linii SSE oraz read()."""

    def __init__(self, content: bytes) -> None:
        self._content = content

    def read(self) -> bytes:
        return self._content

    def __iter__(self) -> Iterator[bytes]:
        yield from self._content.splitlines(keepends=True)


class StubClient:
    """In-process bot-core: stub klasyfikatora i fake knowledge, bez sieci."""

    def __init__(self, client: Any) -> None:
        self._client = client
        self.csrf: str | None = None

    def _headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf} if self.csrf else {}

    def post(self, path: str, body: dict[str, Any]) -> _Body:
        response = self._client.post(path, json=body, headers=self._headers())
        response.raise_for_status()
        return _Body(response.content)

    def get(self, path: str) -> _Body:
        response = self._client.get(path, headers=self._headers())
        response.raise_for_status()
        return _Body(response.content)

    def login(self, login: str, password: str) -> None:
        self.post("/v1/auth/login", {"login": login, "password": password})
        self.csrf = self._client.cookies.get("sb_csrf")


def _stub_client(stack: ExitStack) -> tuple[StubClient, str, str]:
    from bot_core.config import Settings
    from bot_core.main import create_app
    from fastapi.testclient import TestClient

    directory = stack.enter_context(TemporaryDirectory())
    login, password = "h4-stub", "synthetic-h4-stub"
    settings = Settings(
        _env_file=None,
        environment="test",
        classifier_backend="stub",
        knowledge_client="fake",
        accounts_db_path=f"{directory}/accounts.sqlite",
        admin_login=login,
        admin_password=password,
        langfuse_public_key="",
        langfuse_secret_key="",
        mock_bank_url="",
        openrouter_api_key="",
    )
    client = StubClient(stack.enter_context(TestClient(create_app(settings=settings))))
    return client, login, password


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="", help="id po przecinku, np. 1,3,M1")
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--label", default="h4-eval03")
    ap.add_argument("--note", default="")
    ap.add_argument("--usd-classify", type=float, default=ASSUMED_USD_CLASSIFY)
    ap.add_argument("--usd-answer", type=float, default=ASSUMED_USD_ANSWER)
    ap.add_argument("--report", type=Path, help="renderuj raport z surowego JSON, bez uruchamiania")
    ap.add_argument("--thresholds", type=Path, help="JSON z progami; exit 1 przy regresji")
    ap.add_argument(
        "--max-estimated-cost",
        type=float,
        help="przerwij przed logowaniem, gdy konserwatywny szacunek przekracza limit USD",
    )
    ap.add_argument(
        "--stub", action="store_true", help="bot-core w procesie: stub + fake, bez sieci"
    )
    args = ap.parse_args()
    if args.runs < 1:
        ap.error("--runs musi być >= 1")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.report:
        raw = json.loads(args.report.read_text(encoding="utf-8"))
        runs, meta = raw["runs"], raw["meta"]
    else:
        scenarios = load_scenarios()
        if args.only:
            wanted = {s.strip() for s in args.only.split(",")}
            scenarios = [s for s in scenarios if s["id"] in wanted]
        if not scenarios:
            ap.error("wybór --only nie zawiera znanego scenariusza")
        estimated_max = estimate_cost_upper_bound(
            scenarios, args.runs, args.usd_classify, args.usd_answer
        )
        if args.max_estimated_cost is not None and estimated_max > args.max_estimated_cost:
            print(
                f"Odmowa: konserwatywny szacunek {estimated_max:.3f} USD przekracza "
                f"limit {args.max_estimated_cost:.3f} USD.",
                file=sys.stderr,
            )
            return 2
        with ExitStack() as stack:
            if args.stub:
                client, login, password = _stub_client(stack)
            else:
                login = os.environ.get("ADMIN_LOGIN") or os.environ.get("BOT_CORE_ADMIN_LOGIN")
                password = os.environ.get("ADMIN_PASSWORD") or os.environ.get(
                    "BOT_CORE_ADMIN_PASSWORD"
                )
                if not login or not password:
                    print("Ustaw ADMIN_LOGIN i ADMIN_PASSWORD w środowisku.", file=sys.stderr)
                    return 2
                client = Client(args.base)
            client.login(login, password)
            runs = []
            for n in range(args.runs):
                run = [run_scenario(client, sc) for sc in scenarios]
                runs.append(run)
                ok = sum(all(not t["fails"] for t in sc["turns"]) for sc in run)
                print(f"run {n + 1}/{args.runs}: {ok}/{len(run)} scenariuszy OK")
        meta = {
            "label": args.label,
            "note": args.note or ("stub + fake knowledge" if args.stub else ""),
            "base": "(stub bot-core)" if args.stub else "(lokalny bot-core)",
            "stub": bool(args.stub),
            "when": time.strftime("%Y-%m-%d %H:%M"),
            "usd": [args.usd_classify, args.usd_answer],
        }
    usd = meta.get("usd", [args.usd_classify, args.usd_answer])
    metrics = aggregate(runs, usd[0], usd[1])
    gate = None
    if args.thresholds:
        policy = json.loads(args.thresholds.read_text(encoding="utf-8"))
        if not isinstance(policy, dict):
            raise ValueError("Polityka progów musi być obiektem JSON")
        gate = evaluate_thresholds(metrics, policy)
    payload = {"meta": meta, "runs": runs, "metrics": metrics, "gate": gate}
    (args.out_dir / f"{args.label}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (args.out_dir / f"{args.label}.md").write_text(render_md(meta, metrics, gate), encoding="utf-8")
    (args.out_dir / f"{args.label}.html").write_text(
        render_html(meta, metrics, gate), encoding="utf-8"
    )
    print(f"zapisano {args.out_dir / args.label}.{{json,md,html}}")
    if gate is not None and not gate["passed"]:
        for row in gate["violations"]:
            print(
                f"FAIL {row['metric']}: {row['actual']} {row['operator']} {row['threshold']}",
                file=sys.stderr,
            )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
