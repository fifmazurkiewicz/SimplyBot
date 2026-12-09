# Użycie SimplyBot

Stan po Track A MVP (S0–S4) + F1–F5 / G1–G3: czat i głos Track A na żywym
Raggerze (`HttpKnowledgeClient`, grupa `simplybot`). Offline/CI: jawne
`BOT_CORE_KNOWLEDGE_CLIENT=fake` z fixture'ami
(`services/bot-core/src/bot_core/fixtures/knowledge.json`, D-85).

## Czat w przeglądarce

Uruchom bot-core i UI ([instalacja](installation.md)), otwórz http://127.0.0.1:5173.
Zaloguj się (sesja + CSRF). Bot wita się, odpowiada strumieniowo (SSE), pokazuje
**Źródła** / stan dopytania pod odpowiedzią i frazę „Chwileczkę, sprawdzam.”, gdy
szuka dłużej. Admin: **Dokumenty grupy** (upload PDF → Ragger), **Rozmowy**
(cytaty, `trace_id`, surowa odpowiedź Raggera), **Użytkownicy**, prompty/profile.
Wszystkie role: **Ustawienia → Głos** (profil, voice ID, tempo) przed
„Zadzwoń (Track A)”.

## Czat w terminalu

```bash
uv run --package bot-core bot-core-chat
```

Przykładowa rozmowa (treść zależy od indeksu Raggera / fixture'ów):

```
Bot: Dzień dobry, tu SimplyBot. W czym mogę pomóc?
> Ile kosztuje wypłata z bankomatu za granicą?
Bot: …odpowiedź z cytatem źródła…
> Dziękuję, do widzenia
Bot: Dziękuję za rozmowę. Do widzenia.
```

## Przez API

```bash
uv run --package bot-core uvicorn bot_core.main:app --host 127.0.0.1 --port 8080
```

Tura wymaga sesji; zwraca strumień SSE (`sentence`, `filler`, `final`). Pełny
kontrakt: [api-reference.md](api-reference.md). Demo ↔ Ragger:
[demo-ragger.md](demo-ragger.md).

## Co jeszcze nie jest „Done” w produkcie

Track B / zadania `EB-*` — praca właściciela w panelu ElevenLabs (poza kodem
repo). Pełna ewaluacja golden/bench — poza H0 (właściciel). Fazy H1–H4:
trafność TOiPA, stabilność tury, retrieval, polityki — [roadmap.md](roadmap.md).
