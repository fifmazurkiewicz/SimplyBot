import { describe, expect, it } from "vitest";
import { encodeUtterance, parseVoiceInbound, UPLINK_PCM, voiceWsUrl } from "./voiceGateway";

describe("voiceGateway", () => {
  it("eksportuje kontrakt uplink PCM 16 kHz mono s16le (D-95)", () => {
    expect(UPLINK_PCM.sampleRateHz).toBe(16_000);
    expect(UPLINK_PCM.channels).toBe(1);
    expect(UPLINK_PCM.bitsPerSample).toBe(16);
    expect(UPLINK_PCM.encoding).toBe("pcm_s16le");
  });

  it("buduje ws URL z hosta UI (proxy /v1/voice)", () => {
    expect(voiceWsUrl({ protocol: "http:", host: "127.0.0.1:5173" })).toBe(
      "ws://127.0.0.1:5173/v1/voice/ws",
    );
    expect(voiceWsUrl({ protocol: "https:", host: "app.example" })).toBe(
      "wss://app.example/v1/voice/ws",
    );
  });

  it("parsuje ramki inbound z kontraktu", () => {
    expect(parseVoiceInbound('{"type":"ready","conversation_id":"c1"}')).toEqual({
      type: "ready",
      conversation_id: "c1",
      max_call_s: 60,
    });
    expect(
      parseVoiceInbound('{"type":"ready","conversation_id":"c1","max_call_s":45}'),
    ).toEqual({
      type: "ready",
      conversation_id: "c1",
      max_call_s: 45,
    });
    expect(parseVoiceInbound('{"type":"transcript","text":"saldo","confidence":0.9}')).toEqual({
      type: "transcript",
      text: "saldo",
      confidence: 0.9,
    });
    expect(parseVoiceInbound('{"type":"sentence","text":"OK"}')).toEqual({
      type: "sentence",
      text: "OK",
    });
    expect(parseVoiceInbound('{"type":"filler","text":"Chwileczkę, sprawdzam."}')).toEqual({
      type: "filler",
      text: "Chwileczkę, sprawdzam.",
    });
    expect(
      parseVoiceInbound(
        '{"type":"final","intent":"x","route":"y","end_conversation":false,"escalation_reason":null}',
      ),
    ).toEqual({
      type: "final",
      intent: "x",
      route: "y",
      end_conversation: false,
      escalation_reason: null,
    });
    expect(parseVoiceInbound('{"type":"error","code":"empty_utterance"}')).toEqual({
      type: "error",
      code: "empty_utterance",
    });
    expect(parseVoiceInbound('{"type":"barge_in"}')).toEqual({ type: "barge_in" });
    expect(parseVoiceInbound('{"type":"transcript","text":"x","confidence":null}')).toEqual({
      type: "transcript",
      text: "x",
      confidence: 1,
    });
  });

  it("odrzuca uszkodzone ramki", () => {
    expect(parseVoiceInbound("{")).toBeNull();
    expect(parseVoiceInbound('{"type":"ready"}')).toBeNull();
    expect(parseVoiceInbound('{"type":"nope"}')).toBeNull();
  });

  it("koduje wypowiedź stub STT jako UTF-8", () => {
    expect(new TextDecoder().decode(encodeUtterance("cześć"))).toBe("cześć");
  });
});
