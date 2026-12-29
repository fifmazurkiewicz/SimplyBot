# SimplyBot

Bankowy voicebot po polsku, na własnym stosie (bot-core + Ragger + mock-bank). Dane wyłącznie fikcyjne.

- [Wizja i decyzje](vision.md) · [ADR 0001](adr/0001-granice-kontrakty-latencja.md) · [ADR 0002](adr/0002-ragger-boundary.md) · [Architektura](architecture.md) · [Spis diagramów](architecture/diagrams.html)
- [Instalacja](installation.md) · [Demo ↔ Ragger](demo-ragger.md) · [Katalog produktów PKO (RAG)](products-catalog.md) · [Użycie](usage.md) · [API](api-reference.md) · [Rozwój](development.md)
- [Roadmapa](roadmap.md) · [Intencje](intents.md) · [Akcje](actions.md) · [Strategia testów](testing-strategy.md) · [Otwarte pytania](open-questions.md)
- OPS: [retencja RODO](ops-rodo-retention.md) · [podgląd awarii bez treści](observability.md) · [threat model](threat-model.md)
- Głos: [voice gateway](voice-gateway.md) (PCM, VAD, barge-in, VA-10; Gemini Live: `end_call`, 3 s nasłuchu po pożegnaniu) · diagramy: [przepływ tury](architecture/turn-flow.html), [głos](architecture/voice.html)
- Eval TOiPA: [indeks](eval/README.md) · [raport HTML G1+G2](eval/toipa-g1-g2-report.html) · [macierz voice G3](eval/toipa-g3-matrix-voice.md)

Stan: **MVP (S0–S4) Done** na `main`; F1–F5, G1–G3 oraz fazy **I/J** (#209–#220)
(Debug, D-103/D-106, OPS-01/02, harness EVAL-03, docs/głos MIG-08). Gateway
przesyła PCM do bot-core; admin **Debug** pokazuje produkt sesji, dopytanie i
Ragger. Od #322: strumień tokenów w czacie (D-165), ciągłość propozycji (D-166),
zamknięcie rozmowy i okres tabeli (D-167), 3 s nasłuchu po pożegnaniu w głosie (D-168).
Smoke live: [roadmap](roadmap.md).
