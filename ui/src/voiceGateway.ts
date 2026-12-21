/** Klient protokołu voice gateway (`docs/voice-gateway.md`, VA-01 / D-95). */

/** Kontrakt UI → gateway: PCM 16 kHz mono s16le w ramkach binarnych. */
export const UPLINK_PCM = {
  sampleRateHz: 16_000,
  channels: 1,
  bitsPerSample: 16,
  encoding: "pcm_s16le",
} as const;

export type VoiceInbound =
  | { type: "ready"; conversation_id: string; max_call_s: number }
  | { type: "transcript"; text: string; confidence: number }
  | { type: "sentence"; text: string }
  | { type: "filler"; text: string }
  | {
      type: "final";
      intent: string;
      route: string;
      end_conversation: boolean;
      escalation_reason: string | null;
    }
  | { type: "barge_in" }
  | { type: "error"; code: string };

export type VoiceOutbound =
  | {
      type: "start";
      csrf_token: string;
      persona_id?: string;
      profile_id?: string;
      /** Per rozmowa: `chained_elevenlabs` | `gemini_live`. */
      voice_mode?: string;
      /** D-125: grupa dokumentów; serwer sprawdza dostęp konta. */
      doc_group?: string;
    }
  | { type: "end_of_speech" }
  | { type: "end" };

export function voiceWsUrl(
  locationLike: Pick<Location, "protocol" | "host"> = window.location,
): string {
  const scheme = locationLike.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${locationLike.host}/v1/voice/ws`;
}

export function parseVoiceInbound(raw: string): VoiceInbound | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  const type = (data as { type?: unknown }).type;
  if (typeof type !== "string") return null;
  switch (type) {
    case "ready": {
      const conversation_id = (data as { conversation_id?: unknown }).conversation_id;
      const max_call_s = (data as { max_call_s?: unknown }).max_call_s;
      if (typeof conversation_id !== "string") return null;
      // Brak pola (stary gateway): domyślnie 180 s jak VOICE_GATEWAY_MAX_CALL_S.
      const limit =
        typeof max_call_s === "number" && Number.isFinite(max_call_s) && max_call_s > 0
          ? max_call_s
          : 180;
      return { type, conversation_id, max_call_s: limit };
    }
    case "barge_in":
      return { type };
    case "transcript": {
      const text = (data as { text?: unknown }).text;
      const confidence = (data as { confidence?: unknown }).confidence;
      if (typeof text !== "string") return null;
      if (confidence === undefined || confidence === null) {
        return { type, text, confidence: 1 };
      }
      return typeof confidence === "number" ? { type, text, confidence } : null;
    }
    case "sentence":
    case "filler": {
      const text = (data as { text?: unknown }).text;
      return typeof text === "string" ? { type, text } : null;
    }
    case "final": {
      const intent = (data as { intent?: unknown }).intent;
      const route = (data as { route?: unknown }).route;
      const end_conversation = (data as { end_conversation?: unknown }).end_conversation;
      const escalation_reason = (data as { escalation_reason?: unknown }).escalation_reason;
      if (
        typeof intent !== "string" ||
        typeof route !== "string" ||
        typeof end_conversation !== "boolean"
      ) {
        return null;
      }
      if (escalation_reason !== null && typeof escalation_reason !== "string") return null;
      return { type, intent, route, end_conversation, escalation_reason };
    }
    case "error": {
      const code = (data as { code?: unknown }).code;
      return typeof code === "string" ? { type, code } : null;
    }
    default:
      return null;
  }
}

/** Stub STT (dev): tekst UTF-8 jako bajty — nie jest kontraktem produkcyjnym (D-95). */
export function encodeUtterance(text: string): ArrayBuffer {
  return new TextEncoder().encode(text).buffer;
}
