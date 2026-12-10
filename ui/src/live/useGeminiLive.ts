import { useCallback, useEffect, useRef, useState } from "react";
import { askLive, createLiveSession, postLiveTranscript } from "../api";
import { type StopPcmCapture, startPcmCapture } from "../pcmCapture";
import { LivePcmPlayer } from "./livePcmPlayer";
import { connectGemini, LiveSession, type LiveSessionDeps } from "./liveSession";

export type LiveStatus = "idle" | "connecting" | "live" | "ended" | "error";

export interface UseGeminiLive {
  status: LiveStatus;
  userText: string;
  botText: string;
  endReason: "limit" | "closed" | "tool_end" | null;
  error: string | null;
  start(): Promise<void>;
  stop(): void;
}

/**
 * Hook trybu Gemini Live (D-109). Przycisk w zakładce „Rozmowa głosowa” podpina się pod
 * `start`/`stop` po merge feat/voice-tab; mikrofon: PCM 16 kHz z `pcmCapture`.
 */
export function useGeminiLive(overrides: Partial<LiveSessionDeps> = {}): UseGeminiLive {
  const [status, setStatus] = useState<LiveStatus>("idle");
  const [userText, setUserText] = useState("");
  const [botText, setBotText] = useState("");
  const [endReason, setEndReason] = useState<UseGeminiLive["endReason"]>(null);
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<LiveSession | null>(null);
  const micRef = useRef<{ stream: MediaStream; stop: StopPcmCapture } | null>(null);
  const playerRef = useRef<LivePcmPlayer | null>(null);

  const releaseMic = useCallback(() => {
    micRef.current?.stop();
    for (const track of micRef.current?.stream.getTracks() ?? []) track.stop();
    micRef.current = null;
    playerRef.current?.close();
    playerRef.current = null;
  }, []);

  const start = useCallback(async () => {
    if (sessionRef.current) return;
    setStatus("connecting");
    setError(null);
    setEndReason(null);
    setUserText("");
    setBotText("");
    try {
      const info = await createLiveSession();
      const player = new LivePcmPlayer();
      playerRef.current = player;
      const session = new LiveSession(
        info,
        {
          connect: connectGemini,
          ask: askLive,
          transcript: postLiveTranscript,
          playAudio: (b64) => player.enqueue(b64),
          stopPlayback: () => player.stop(),
          ...overrides,
        },
        {
          onUserText: setUserText,
          onBotText: setBotText,
          onError: (m) => {
            setError(m);
            setStatus("error");
          },
          onEnded: (reason) => {
            sessionRef.current = null;
            releaseMic();
            setEndReason(reason);
            setStatus((s) => (s === "error" ? s : "ended"));
          },
        },
      );
      sessionRef.current = session;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      await session.start();
      const stopCapture = await startPcmCapture(stream, (pcm) => session.sendAudio(pcm));
      micRef.current = { stream, stop: stopCapture };
      setStatus("live");
    } catch (failure) {
      sessionRef.current?.stop();
      sessionRef.current = null;
      releaseMic();
      setError(failure instanceof Error ? failure.message : "live_failed");
      setStatus("error");
    }
  }, [overrides, releaseMic]);

  const stop = useCallback(() => sessionRef.current?.stop(), []);

  useEffect(
    () => () => {
      sessionRef.current?.stop();
      releaseMic();
    },
    [releaseMic],
  );

  return { status, userText, botText, endReason, error, start, stop };
}
