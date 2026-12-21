import { vi } from "vitest";
import turnGoodbye from "./fixtures/turn-goodbye.sse?raw";
import turnKnowledge from "./fixtures/turn-knowledge.sse?raw";
import turnNoEvidence from "./fixtures/turn-no-evidence.sse?raw";

export const GREETING = "Dzień dobry, tu SimplyBot. W czym mogę pomóc?";

// Nagrane z prawdziwego bot-core (TestClient, 2026-11-29); kontrakt: docs/api-reference.md.
const FIXTURES = {
  "turn-goodbye": turnGoodbye,
  "turn-knowledge": turnKnowledge,
  "turn-no-evidence": turnNoEvidence,
};

export function fixture(name: keyof typeof FIXTURES): string {
  return FIXTURES[name];
}

export function sse(body: string | ReadableStream<Uint8Array>): Response {
  return new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } });
}

export function event(name: string, data: unknown): string {
  return `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
}

export function final(extra: Record<string, unknown> = {}): string {
  return event("final", {
    intent: "unclassified",
    route: "knowledge",
    citations: [],
    end_conversation: false,
    escalation_reason: null,
    ...extra,
  });
}

/** Strumień, który wysyła podane fragmenty i zostaje otwarty, dopóki żądanie nie zostanie przerwane. */
export function openStream(signal: AbortSignal | null | undefined, ...chunks: string[]) {
  const encoder = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      signal?.addEventListener("abort", () =>
        controller.error(new DOMException("aborted", "AbortError")),
      );
    },
  });
}

type Handler = (init: RequestInit | undefined, call: number) => Response | Promise<Response>;

export type TestMe = {
  id: string;
  login: string;
  role: "admin" | "user";
  must_change_password: boolean;
};

export const TEST_ME: TestMe = {
  id: "u1",
  login: "tester",
  role: "user",
  must_change_password: false,
};

export type FakeBotCoreOptions = {
  start?: Handler;
  initiallyAuthed?: boolean;
  me?: TestMe;
  loginStatus?: number;
  loginRetryAfterSec?: number;
  /** Grupy dokumentów konta poza bazową (domyślnie żadnych). */
  extraGroups?: { group_id: string; name: string; access: string; is_default: boolean }[];
};

/** Podmienia `fetch` na granicy sieci: auth + POST /v1/conversations i POST .../turns. */
export function fakeBotCore(turns: Handler[], startOrOptions?: Handler | FakeBotCoreOptions) {
  const options: FakeBotCoreOptions =
    typeof startOrOptions === "function" ? { start: startOrOptions } : (startOrOptions ?? {});
  const me = options.me ?? TEST_ME;
  const start = options.start;
  let conversations = 0;
  let extraGroups: { group_id: string; name: string; access: string; is_default: boolean }[] = [
    ...(options.extraGroups ?? []),
  ];
  let defaultGroup = "simplybot";
  const deletedGroups: string[] = [];
  let turnCalls = 0;
  let authed = options.initiallyAuthed ?? true;
  let voiceSettings: {
    profile_id: string | null;
    elevenlabs_voice_id: string | null;
    speech_rate: number | null;
  } = { profile_id: null, elevenlabs_voice_id: null, speech_rate: null };
  const defaultBotProfiles = {
    profiles: [
      {
        id: "prof_formal",
        name: "Bank formalny",
        elevenlabs_voice_id: "",
        speech_rate: 0.95,
        voice_prompt: null as string | null,
        default: true,
      },
    ],
    defaults: [
      {
        id: "prof_formal",
        name: "Bank formalny",
        elevenlabs_voice_id: "",
        speech_rate: 0.95,
        voice_prompt: null as string | null,
        default: true,
      },
    ],
  };
  let botProfiles = structuredClone(defaultBotProfiles);
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/v1/me")) {
      return authed
        ? Response.json(me)
        : new Response(JSON.stringify({ detail: { error: { code: "unauthenticated" } } }), {
            status: 401,
          });
    }
    if (url.endsWith("/v1/auth/login")) {
      if (options.loginStatus && options.loginStatus !== 200) {
        const headers =
          options.loginRetryAfterSec !== undefined
            ? { "Retry-After": String(options.loginRetryAfterSec) }
            : undefined;
        return new Response(null, { status: options.loginStatus, headers });
      }
      authed = true;
      return Response.json(me);
    }
    if (url.endsWith("/v1/auth/logout")) {
      authed = false;
      return new Response(null, { status: 204 });
    }
    if (url.endsWith("/v1/auth/password")) {
      return Response.json(me);
    }
    if (url.endsWith("/v1/voice/voices")) {
      return Response.json({
        source: "elevenlabs",
        voices: [
          { id: "voice_pl_1", name: "Zofia", language: "pl", preview_url: "https://x/p.mp3" },
          { id: "voice_en_1", name: "Adam", language: "en", preview_url: null },
        ],
      });
    }
    if (url.endsWith("/v1/bot-profiles")) {
      return Response.json({
        profiles: [
          { id: "prof_formal", name: "Bank formalny", default: true },
          { id: "prof_casual", name: "Bank swobodny", default: false },
        ],
        default_profile_id: "prof_formal",
      });
    }
    if (url.endsWith("/v1/live/options")) {
      return Response.json({
        voices: ["Zephyr", "Kore", "Puck"],
        languages: ["pl-PL", "en-US"],
        silence_ms_min: 200,
        silence_ms_max: 2000,
        capabilities: {
          language_code: true,
          affective_dialog: false,
          proactive_audio: false,
          temperature: false,
        },
        audition_url: "https://aistudio.google.com/live",
      });
    }
    if (url.endsWith("/v1/me/voice-settings")) {
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "DELETE") {
        voiceSettings = {
          profile_id: null,
          elevenlabs_voice_id: null,
          speech_rate: null,
        };
        return new Response(null, { status: 204 });
      }
      if (method === "PUT") {
        const body = init?.body
          ? (JSON.parse(String(init.body)) as {
              profile_id?: string | null;
              elevenlabs_voice_id?: string | null;
              speech_rate?: number | null;
              voice_mode?: "chained_elevenlabs" | "gemini_live";
              live?: Record<string, unknown>;
            })
          : {};
        voiceSettings = {
          profile_id: body.profile_id ?? null,
          elevenlabs_voice_id: body.elevenlabs_voice_id ?? null,
          speech_rate: body.speech_rate ?? null,
          ...(body.voice_mode ? { voice_mode: body.voice_mode } : {}),
          ...(body.live ? { live: body.live as never } : {}),
        };
        return Response.json(voiceSettings);
      }
      return Response.json(voiceSettings);
    }
    if (url.endsWith("/v1/admin/settings/bot-profiles")) {
      const method = (init?.method ?? "GET").toUpperCase();
      if (method === "PUT") {
        const body = init?.body
          ? (JSON.parse(String(init.body)) as {
              reset?: boolean;
              profiles?: Array<{
                id: string;
                name: string;
                elevenlabs_voice_id: string;
                speech_rate: number;
                voice_prompt: string | null;
                default: boolean;
              }>;
            })
          : {};
        if (body.reset) {
          botProfiles = structuredClone(defaultBotProfiles);
        } else if (body.profiles) {
          botProfiles = {
            profiles: body.profiles.map((row) => ({
              ...row,
              voice_prompt: row.voice_prompt?.trim() ? row.voice_prompt : null,
            })),
            defaults: defaultBotProfiles.defaults,
          };
        }
        return Response.json(botProfiles);
      }
      return Response.json(botProfiles);
    }
    if (url.endsWith("/v1/admin/settings/prompts")) {
      const method = (init?.method ?? "GET").toUpperCase();
      const payload = {
        text: "DEFAULT TEXT PROMPT",
        voice: "DEFAULT VOICE PROMPT",
        text_is_custom: false,
        voice_is_custom: false,
        defaults: { text: "DEFAULT TEXT PROMPT", voice: "DEFAULT VOICE PROMPT" },
      };
      if (method === "PUT") {
        const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
        if (body.reset_text || body.reset_voice) return Response.json(payload);
        return Response.json({
          ...payload,
          text: typeof body.text === "string" ? body.text : payload.text,
          voice: typeof body.voice === "string" ? body.voice : payload.voice,
          text_is_custom: typeof body.text === "string",
          voice_is_custom: typeof body.voice === "string",
        });
      }
      return Response.json(payload);
    }
    if (url.endsWith("/v1/accounts") && (init?.method ?? "GET").toUpperCase() === "GET") {
      return Response.json({ accounts: [me] });
    }
    if (url.endsWith("/v1/accounts") && (init?.method ?? "GET").toUpperCase() === "POST") {
      const body = init?.body ? (JSON.parse(String(init.body)) as Partial<TestMe>) : {};
      return Response.json(
        {
          id: "new1",
          login: body.login ?? "new",
          role: body.role ?? "user",
          must_change_password: true,
        },
        { status: 201 },
      );
    }
    if (
      new URL(url, "http://x").pathname === "/v1/group-documents" &&
      (init?.method ?? "GET").toUpperCase() === "GET"
    ) {
      return Response.json({
        group_id: "simplybot",
        documents: [],
        upload: { formats: ["pdf"], max_bytes: 25 * 1024 * 1024 },
      });
    }
    if (
      new URL(url, "http://x").pathname === "/v1/group-documents" &&
      (init?.method ?? "GET").toUpperCase() === "POST"
    ) {
      return Response.json(
        {
          group_id: "simplybot",
          documents: [
            {
              doc_id: "doc1",
              filename: "toip.pdf",
              title: "toip.pdf",
              status: "queued",
              job_id: "job1",
              version: 1,
            },
          ],
        },
        { status: 202 },
      );
    }
    if (url.includes("/v1/group-documents/jobs/")) {
      return Response.json({
        job_id: "job1",
        doc_id: "doc1",
        status: "completed",
        chunks_count: 1,
        error_code: null,
      });
    }
    const method = (init?.method ?? "GET").toUpperCase();
    const path = new URL(url, "http://x").pathname;
    const baseGroup = {
      group_id: "simplybot",
      name: "simplybot",
      access: me.role === "admin" ? "admin" : "default",
      is_default: true,
    };
    if (path === "/v1/me/groups" && method === "GET") {
      return Response.json({ groups: [baseGroup, ...extraGroups], default_group: defaultGroup });
    }
    if (path === "/v1/me/groups/default" && method === "PUT") {
      defaultGroup = JSON.parse(String(init?.body)).group_id;
      return new Response(null, { status: 204 });
    }
    if (path === "/v1/groups" && method === "POST") {
      const name = String(JSON.parse(String(init?.body)).name);
      const group = {
        group_id: name.toLowerCase().replace(/\s+/g, "-"),
        name,
        access: "owner",
        is_default: false,
      };
      extraGroups.push(group);
      return Response.json(group, { status: 201 });
    }
    if (path === "/v1/admin/groups" && method === "GET") {
      return Response.json({
        groups: [baseGroup, ...extraGroups].map((g) => ({
          ...g,
          members: g.is_default ? [] : [{ account_id: "a1", login: "owner1", role: "owner" }],
        })),
      });
    }
    if (path.startsWith("/v1/admin/groups/") && method === "DELETE") {
      const id = decodeURIComponent(path.split("/").pop() ?? "");
      extraGroups = extraGroups.filter((g) => g.group_id !== id);
      deletedGroups.push(url);
      return new Response(null, { status: 204 });
    }
    if (/^\/v1\/groups\/[^/]+\/members$/.test(path)) {
      if (method === "POST") {
        const login = String(JSON.parse(String(init?.body)).login);
        return Response.json(
          {
            members: [
              { account_id: "a1", login: "owner1", role: "owner" },
              { account_id: "m1", login, role: "member" },
            ],
          },
          { status: 201 },
        );
      }
      return Response.json({ members: [{ account_id: "a1", login: "owner1", role: "owner" }] });
    }
    if (/^\/v1\/conversations\/[^/]+\/doc-group$/.test(path) && method === "PUT") {
      return Response.json({ doc_group: JSON.parse(String(init?.body)).doc_group });
    }
    if (url.endsWith("/v1/conversations")) {
      conversations += 1;
      if (start) return start(init, conversations);
      const created = init?.body ? (JSON.parse(String(init.body)) as { doc_group?: string }) : {};
      return Response.json(
        {
          conversation_id: `c${conversations}`,
          greeting: GREETING,
          doc_group: created.doc_group ?? defaultGroup,
        },
        { status: 201 },
      );
    }
    const handler = turns[turnCalls] ?? turns[turns.length - 1];
    turnCalls += 1;
    return handler(init, turnCalls);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
