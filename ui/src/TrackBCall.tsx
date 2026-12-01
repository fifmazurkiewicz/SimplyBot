/**
 * EB-08: placeholder „Zadzwoń (Track B)” — bez widgetu ElevenLabs.
 * Integracja widgetu w S5; nie rusza Track A / voice gateway.
 */
export function TrackBCall() {
  return (
    <section className="voice-call" aria-label="Rozmowa głosowa Track B">
      <div className="voice-call-controls">
        <button
          type="button"
          disabled
          title="EB-08: widget ElevenLabs — wkrótce"
          aria-disabled="true"
        >
          Zadzwoń (Track B)
        </button>
      </div>
      <p className="hint">Placeholder EB-08 — Track B (ElevenLabs widget) jeszcze niedostępny.</p>
    </section>
  );
}
