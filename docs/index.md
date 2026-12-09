# SimplyBot

Bankowy voicebot po polsku, budowany dwa razy (Track A: własny stos, Track B:
ElevenLabs Agents) do porównania podejść. Dane wyłącznie fikcyjne.

- [Wizja i decyzje](vision.md) · [ADR 0001](adr/0001-granice-kontrakty-latencja.md) · [Architektura](architecture.md)
- [Instalacja](installation.md) · [Demo ↔ Ragger](demo-ragger.md) · [Katalog produktów PKO (RAG)](products-catalog.md) · [Track B: ElevenLabs](elevenlabs-track-b.md) · [Użycie](usage.md) · [API](api-reference.md) · [Rozwój](development.md)
- [Roadmapa](roadmap.md) · [Intencje](intents.md) · [Akcje](actions.md) · [Strategia testów](testing-strategy.md) · [Otwarte pytania](open-questions.md)
- Eval TOiPA (G1–G3): [scenariusze](eval/toipa-g1-scenarios.md) · [raport HTML](eval/toipa-g1-g2-report.html) · [macierz voice G3](eval/toipa-g3-matrix-voice.md)

Głos Track A przesyła PCM do [gateway](voice-gateway.md). Gateway obsługuje
ElevenLabs STT/TTS i rozmawia z bot-core, który kieruje pytania o dokumenty
do Raggera. Administrator może otworzyć **Debug**, wybrać rozmowę i turę,
a następnie sprawdzić produkt sesji, powód dopytania, żądanie do Raggera
i jego wynik. Stan smoke live jest w [roadmapie](roadmap.md).
