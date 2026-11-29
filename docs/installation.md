# Instalacja SimplyBot

Przebudowa na bankowego voicebota (branch `rebuild/bank-voicebot`). Kontekst:
[vision](vision.md), granice i kontrakty: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).

## Wymagania

- [uv](https://docs.astral.sh/uv/) 0.12+ (instaluje też Pythona 3.12, jeśli go brak)
- Node.js 22 (wersja w `ui/.nvmrc`) i npm — dla UI
- Git
- Docker nie jest wymagany. Opcjonalnie (od SH-06, `docker compose`) — lokalnie
  przez OrbStack: dodaj `~/.orbstack/bin` do `PATH`.

## Instalacja

```bash
git clone <adres-repozytorium> SimplyBot
cd SimplyBot
uv sync            # Python 3.12 + wszystkie serwisy workspace'u + narzędzia dev
uv sync --group docs   # opcjonalnie: MkDocs (kolejne zwykłe `uv sync` usuwa tę grupę)
```

## Uruchomienie serwisów

```bash
uv run --package bot-core  uvicorn bot_core.main:app  --reload --port 8000
uv run --package mock-bank uvicorn mock_bank.main:app --reload --port 8001
```

Sprawdzenie: `curl localhost:8000/health` i `curl localhost:8001/health` →
`{"status": "ok", ...}`.

bot-core trzyma rozmowy w pamięci procesu (S0): uruchamiaj jeden worker na
`127.0.0.1`; restart i `--reload` czyszczą rozmowy.

## UI (czat w przeglądarce)

```bash
cd ui
npm ci                 # dokładnie wersje z package-lock.json
npm run dev            # http://127.0.0.1:5173 — /v1 przez proxy do bot-core :8000
```

Najpierw uruchom bot-core (wyżej). Nowe zależności dodawaj z karencją 14 dni:
`npm install --save-exact <pakiet>@<wersja> --before=<data sprzed 14 dni>` i sprawdź
wiek wersji w rejestrze (`npm view --before` ignoruje datę — wybieraj wersję po polu `time`).

## Rozmowa z botem (S0)

```bash
uv run --package bot-core bot-core-chat     # czat w terminalu, w procesie
```

Przez HTTP (SSE): przykład `curl` w [api-reference.md](api-reference.md). Wiedza
pochodzi z fikcyjnych dokumentów (`FakeKnowledgeClient`, D-85).

## Zmienne środowiskowe

```bash
cp .env.example .env   # potem uzupełnij lokalnie; .env jest w .gitignore
```

| Zmienna | Przyrost | Opis |
|---|---|---|
| `BOT_CORE_ENVIRONMENT` | S0 | `local` / `test` / `production`; `production` wymaga kont (CORE-14) |
| `BOT_CORE_ACCOUNTS_DB_PATH` | S2 | SQLite kont SimplyBota; CLI: `python -m bot_core.accounts create-admin --login …` |
| `BOT_CORE_SESSION_COOKIE_SECURE` | S2 | `true` w HTTPS; lokalnie `false` |
| `BOT_CORE_SESSION_IDLE_TIMEOUT_MIN_*`, `BOT_CORE_SESSION_ABSOLUTE_TIMEOUT_H_*` | S2 | wygasanie sesji user/admin |
| `BOT_CORE_LOGIN_MAX_ATTEMPTS`, `BOT_CORE_LOGIN_LOCKOUT_MIN`, `BOT_CORE_LOGIN_MAX_ATTEMPTS_IP` | S2 | limit brute-force logowania |
| `BOT_CORE_BOOTSTRAP_ADMIN_LOGIN`, `BOT_CORE_BOOTSTRAP_ADMIN_PASSWORD_HASH` | S2 | bootstrap admina w production (hash, nie hasło) |
| `BOT_CORE_KNOWLEDGE_CLIENT` | S0 | `fake` (MVP, D-85) albo `http` (S4) |
| `BOT_CORE_TIMEOUT_KNOWLEDGE_S`, `BOT_CORE_TIMEOUT_FIRST_SENTENCE_S`, `BOT_CORE_FILLER_AFTER_S` | S0 | timeouty w sekundach (ADR 0001 §5); filler musi być krótszy od budżetu pierwszego zdania |
| `BOT_CORE_TIMEOUT_CLASSIFY_S`, `BOT_CORE_TIMEOUT_TOOL_S` | S1 | timeouty klasyfikacji LLM i narzędzi mock-banku |
| `BOT_CORE_MOCK_BANK_URL` | S1 | adres mock-banku; pusty → `FakeBankClient` (bez sieci); w `.env.example` przykład `http://127.0.0.1:8001` |
| `BOT_CORE_MOCK_BANK_TOKEN` | S1 | Bearer do mock-banku; wymagany, gdy URL niepusty; ta sama wartość co `MOCK_BANK_TOKEN` |
| `MOCK_BANK_TOKEN` | S1 | token po stronie mock-banku; lokalnie losowy ciąg |
| `OPENROUTER_API_KEY` | S1 | klucz OpenRouter (sekret — tylko w `.env`) |
| `OPENROUTER_MODEL` | S1 | model LLM, domyślnie `google/gemini-3.8-flash` |

Klucze ElevenLabs (S3), Langfuse i Sentry (S2) oraz Raggera (S4) dochodzą
razem ze swoimi przyrostami. Sekretów nie wklejaj do czatu ani do commitów.

## Stary prototyp (historia)

Poprzednia wersja (czat RAG na langchain 0.0.x + Qdrant + Streamlit, upload,
embeddingi, stary SDK ElevenLabs) została usunięta w MIG-03. Kod sprzed
usunięcia: commit `50bea29f861c158396461a9cc3a38905470a8bf3`
(`legacy/simplybot/` w drzewie tego commita).
