import { useEffect, useState } from "react";

/** D-169: ID agenta ElevenLabs z konfiguracji builda (publiczny agent; bez klucza API w przeglądarce). */
const CONFIGURED_AGENT_ID: string = (import.meta.env.VITE_ELEVENLABS_AGENT_ID ?? "").trim();

interface Props {
  agentId?: string;
}

/**
 * Zakładka demo (D-169): osadzony oficjalny widget ElevenLabs Agents. Odpowiada wyłącznie agent
 * ElevenLabs; zakładka nie łączy się z bot-core, Raggerem ani mock-bankiem i nic nie zapisuje.
 * Widget (paczka npm, ładowana dopiero tutaj) jest elementem tylko na czas widoku: odmontowanie
 * usuwa element z DOM, co zamyka sesję i mikrofon.
 */
export function ElevenLabsView({ agentId = CONFIGURED_AGENT_ID }: Props) {
  const id = agentId.trim();
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!id) return;
    let alive = true;
    import("@elevenlabs/convai-widget-embed").then(
      () => alive && setLoaded(true),
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
    };
  }, [id]);

  return (
    <section className="view" aria-labelledby="elevenlabs-title">
      <h2 id="elevenlabs-title">ElevenLabs</h2>
      <p>Ta zakładka rozmawia bezpośrednio z agentem ElevenLabs, bez SimplyBota.</p>
      {!id ? (
        <p role="status">
          Agent ElevenLabs nie jest skonfigurowany. Ustaw w pliku <code>.env</code> zmienną{" "}
          <code>VITE_ELEVENLABS_AGENT_ID</code> (ID publicznego agenta z panelu ElevenLabs), a
          następnie uruchom UI ponownie.
        </p>
      ) : failed ? (
        <p role="alert">Nie udało się załadować widgetu ElevenLabs. Odśwież stronę.</p>
      ) : loaded ? (
        <elevenlabs-convai agent-id={id} />
      ) : (
        <p role="status">Ładowanie widgetu…</p>
      )}
    </section>
  );
}
