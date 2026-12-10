/**
 * Smoke Gemini Live (D-109): prawdziwy `LiveSession` + SDK + bot-core, wejście tekstowe.
 * Użycie: node --experimental-transform-types --env-file=.env scripts/gemini_live_smoke.mts <base_url> "<pytanie>" "<odpowiedź na dopytanie>"
 * Konto: SMOKE_LOGIN / SMOKE_PASSWORD z env (konto istnieje w bot-core, np. ADMIN_LOGIN/ADMIN_PASSWORD).
 * Płatne (Gemini Live + OpenRouter), ~0,01 USD; nie wypisuje tokenów ani kluczy.
 */
import { connectGemini, LiveSession } from "../ui/src/live/liveSession.ts";

const [base, question, followUp] = process.argv.slice(2);
if (!base || !question) throw new Error("usage: <base_url> <question> [follow_up]");
const login = process.env.SMOKE_LOGIN ?? "";
const password = process.env.SMOKE_PASSWORD ?? "";

const jar = new Map<string, string>();
function remember(res: Response): void {
  for (const line of res.headers.getSetCookie()) {
    const [pair] = line.split(";");
    const [k, ...v] = pair.split("=");
    jar.set(k, v.join("="));
  }
}
const cookie = () => [...jar].map(([k, v]) => `${k}=${v}`).join("; ");
async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(base + path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Cookie: cookie(),
      "X-CSRF-Token": jar.get("sb_csrf") ?? "",
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  remember(res);
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

await api("/v1/auth/login", { login, password });
const info = await api<import("../ui/src/api.ts").LiveSessionInfo>("/v1/live/sessions");
console.log("session ok model=%s max_call_s=%d", info.model, info.max_call_s);

const t0 = Date.now();
let audioBytes = 0;
let turns = 0;
let waiter: (() => void) | null = null;
const log = (m: string) => console.log(`[+${((Date.now() - t0) / 1000).toFixed(1)}s] ${m}`);

const session = new LiveSession(
  info,
  {
    connect: connectGemini,
    ask: async (id, query) => {
      log(`TOOL ask_simplybot query=${JSON.stringify(query)}`);
      const r = await api<{ answer: string; clarification_needed: boolean }>(
        `/v1/live/${id}/ask`,
        { query },
      );
      log(`TOOL result clarification=${r.clarification_needed} answer=${JSON.stringify(r.answer)}`);
      return r as never;
    },
    transcript: async (id, role, text) => {
      log(`TRANSCRIPT ${role}: ${text}`);
      await api(`/v1/live/${id}/transcript`, { role, text });
    },
    playAudio: (b64) => {
      audioBytes += Math.floor((b64.length * 3) / 4);
    },
    stopPlayback: () => {},
  },
  {
    onEnded: (reason) => {
      log(`ended: ${reason}`);
      waiter?.();
    },
    onError: (m) => log(`error: ${m}`),
  },
);

await session.start();
const done = new Promise<void>((resolve) => {
  waiter = resolve;
});
const hardStop = setTimeout(() => session.stop(), 58_000);

async function say(text: string): Promise<void> {
  log(`USER (text): ${text}`);
  session.sendText(text);
  // Tura kończy się, gdy model zaczął mówić i przez 4 s nie dochodzi nowe audio (max 40 s).
  const started = Date.now();
  const before = audioBytes;
  let last = audioBytes;
  let quietSince = Date.now();
  while (Date.now() - started < 40_000) {
    await new Promise((r) => setTimeout(r, 500));
    if (audioBytes !== last) {
      last = audioBytes;
      quietSince = Date.now();
    } else if (audioBytes > before && Date.now() - quietSince > 4000) break;
  }
  turns++;
}
await say(question);
if (followUp) await say(followUp);
clearTimeout(hardStop);
session.stop();
await Promise.race([done, new Promise((r) => setTimeout(r, 2000))]);
console.log("turns=%d audio_bytes=%d (≈%ss @24kHz)", turns, audioBytes, (audioBytes / 48000).toFixed(1));

const dbg = await fetch(`${base}/v1/admin/conversations/${info.conversation_id}`, {
  headers: { Cookie: cookie() },
});
console.log("admin conversation view status=%d", dbg.status);
if (dbg.ok) {
  const d = (await dbg.json()) as { channel?: string; turns?: { role: string; text: string; intent?: string }[] };
  console.log("channel=%s", d.channel);
  for (const t of d.turns ?? []) console.log(`  ${t.role} [${t.intent ?? "-"}] ${t.text}`);
}
process.exit(0);
