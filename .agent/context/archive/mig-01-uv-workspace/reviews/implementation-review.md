# Implementation review — MIG-01 (uv workspace, Python 3.12)

- Data: 2026-11-29
- Recenzent: świeży, niezależny agent (implementation-review); bez edycji kodu.
- Baza: `3191aff` (HEAD `rebuild/bank-voicebot`), niezacommitowane drzewo robocze.
- Zakres: `pyproject.toml`, `.python-version`, `uv.lock`, `services/**`,
  `legacy/` (tylko rename), usunięte `requirements*.txt`, `scripts/*.py`,
  `README.md`, `docs/{installation,development,usage,api-reference,architecture}.md`,
  rekordy `mig-01`. Pliki SH-03/04 (`docs/adr`, `docs/vision.md`, `docs/roadmap*`,
  `.agent/context/changes/sh-03-04-frame-adr`) — poza zakresem.
- Graft: serwer MCP niedostępny (connection closed); orientacja przez `rg`/`git`.

## Wynik: **Revise**

Rdzeń zmiany jest poprawny: świeży sync z locka, cztery kontrole jakości,
build pakietów i start serwisów działają. Revise wynika z dwóch średnich
problemów, które ujawnią się przy najbliższych krokach (merge
`feat/intent-datasets`, dodanie `voice/*`), oraz kilku drobnych. Każdy ma rekord
w `review-decisions.md` (Proposed: Fix now, open).

## Pokrycie planu

| Krok | Ocena | Dowód |
|---|---|---|
| P-1 legacy + usunięcie Poetry/requirements | OK | 17 renamów `R` w indeksie, `requirements*.txt` usunięte |
| P-2 root workspace | OK, z uwagą REV-002 | `uv lock --check`, `uv sync --locked` |
| P-3 serwisy + testy `/health` | OK | pytest 2 passed; uvicorn mock-bank `/health` 200, `/docs` 200 |
| P-4 weryfikacja | OK | powtórzone niżej |
| P-5 dokumentacja | OK, z uwagą REV-003 | grep: brak `pip install`/`poetry`/`requirements` w installation/development |
| P-6 sekrety | OK | patrz „Bezpieczeństwo” |
| P-7 review + commit | w toku | REV-005 (stan indeksu) |

## Ustalenia

### Średnie

**M-1 (REV-001) — merge `feat/intent-datasets` złamie `ruff check .` i `ruff format --check .` z roota.**
`/Users/Filip/dev/SimplyBot-datasets/datasets/intents/{validate.py,check_validator.py}`
sprawdzone tą konfiguracją (`--config pyproject.toml`): 6 błędów —
`check_validator.py:3` I001, `:25` S603, `:83` E501; `validate.py:3` I001,
`:117` S506 (fałszywy alarm: `UniqueLoader` dziedziczy po `yaml.SafeLoader`),
`:122` E501 — oraz 2 pliki do przeformatowania. Kryterium sukcesu frame'u
(„ruff przechodzi z roota”) i przyszły CI z SH-05 padną zaraz po merge'u.
Dodatkowo `check_validator.py` (unittest + PyYAML) nie jest zbierany przez
`pytest` (`testpaths = ["services"]`, nazwa nie `test_*.py`), a PyYAML jest w
środowisku tylko przez grupę `docs`.
*Poprawka:* uzgodnić z właścicielem worktree datasets przed merge'em:
`ruff check --fix` + `ruff format` w `datasets/`, `# noqa: S506` z uzasadnieniem
(SafeLoader) i `# noqa: S603` (stały argv z `sys.executable`), zawinięcie linii;
albo świadomy `per-file-ignores` dla `datasets/**` w root `pyproject.toml`.
Zdecydować, czy SH-05 uruchamia walidator osobno
(`uv run --no-project --with pyyaml ...`, jak w jego README) czy `pyyaml`
trafia do grupy `dev`. Po merge'u: `uv run ruff check . && uv run ruff format --check .`.

**M-2 (REV-002) — glob `voice/*` łamie cały workspace, gdy w `voice/` pojawi się katalog bez `pyproject.toml`.**
`pyproject.toml:33` (`members = ["services/*", "voice/*"]`). Zweryfikowane w
kopii w scratchpadzie: sam `voice/gateway/README.md` daje
`error: Workspace member ... is missing a pyproject.toml (matches: voice/*)` dla
`uv lock`/`uv sync`/`uv run`. ADR 0001 §6 i D-18 przewidują `voice/elevenlabs` jako
„konfigurację agenta EL jako kod” (Track B, EB-02) — najpewniej nie pakiet
Pythona. Wtedy EB-02 zablokuje każdemu `uv run`. Ten sam efekt dla katalogu
w `services/` bez `pyproject.toml` (np. same notatki Raggera).
*Poprawka:* `members = ["services/*"]` i dopisywanie `voice/gateway` jawnie przy
VA-02, albo `exclude = ["voice/elevenlabs"]` w `[tool.uv.workspace]`; zdanie w
`docs/development.md`, że każdy katalog pasujący do globu musi mieć
`pyproject.toml`. (Fakt, że nowy członek nie instaluje się bez wpisu w root
`dependencies` + `[tool.uv.sources]`, jest poprawnie opisany w
`docs/development.md:17-19` — sprawdzone: bez wpisu `import` nowego pakietu
kończy się `ModuleNotFoundError`.)

### Niskie

**L-1 (REV-003) — README/dokumentacja: komendy niespójne z uv i portami.**
- `README.md:63-77`: przykładowy workflow, edytowany w tej zmianie, robi
  `mkdocs gh-deploy --force` także na `pull_request` (deploy z PR; fork PR bez
  uprawnień zapisu), `actions/checkout@v3` bez `fetch-depth: 0` (plugin
  git-revision-date-localized potrzebuje historii), bez `permissions`, bez
  `--locked`. Zmiana nadaje mu wygląd aktualnego wzorca przed SH-05.
- `README.md:45` `mkdocs build` bez `uv run`.
- `README.md:38` docs pod `localhost:8000` — kolizja z bot-core (ADR §6: 8000).
- `README.md:106` „Python 3.10+”.
- `uv sync --group docs` + później zwykłe `uv sync` usuwa pakiety docs
  (sync dokładny), więc `uv run mkdocs serve` przestaje działać.
*Poprawka:* usunąć przykład workflow (CI to SH-05) albo: tylko `push` na `main`,
`permissions: contents: write`, `fetch-depth: 0`, `uv sync --locked --group docs`;
`uv run mkdocs build`; `uv run --group docs mkdocs serve -a 127.0.0.1:8003`
(albo nota o porcie); oznaczyć sekcję wymagań jako legacy.

**L-2 (REV-004) — świeżość zależności (supply chain).**
`uv.lock` zawiera 21 pakietów wydanych w ostatnich 14 dniach, m.in. `uvicorn
0.55.0` (2026-11-28), `httpx 0.29.0` i `mkdocs-git-revision-date-localized-plugin
1.7.2` (2026-11-26), `platformdirs 4.14.9` (2026-11-27). Specyfikatory bez dolnych
granic (`services/*/pyproject.toml`, root `dependency-groups`) — `uv lock
--upgrade` może przeskoczyć wersję główną bez sygnału.
*Poprawka:* rozważyć okres karencji `[tool.uv] exclude-newer` (data ~14 dni
wstecz) i ponowny `uv lock`; dodać dolne granice dla bezpośrednich zależności
(`fastapi>=…`, `uvicorn[standard]>=…`). Decyzja autora; wpływ niski przy
lokalnym prototypie.

**L-3 (REV-005) — stan indeksu przed commitem (P-7).**
`git status`: `DA pyproject.toml` (nowy plik tylko intent-to-add), `uv.lock` i
`services/**` jako intent-to-add, `README.md`/`docs/*`/`scripts/*` niezastage'owane,
`evidence.md`/`progress.md` nieśledzone. `git diff --cached` = same usunięcia
i renamy. Zwykły `git commit` utrwaliłby repo **bez** root `pyproject.toml` i
`uv.lock`. W tym samym drzewie leżą też pliki SH-03/04.
*Poprawka:* stage'ować jawnie ścieżki MIG-01, sprawdzić `git diff --cached --stat`,
po commicie `git show --stat HEAD` i `uv lock --check` na czystym checkoutcie;
SH-03/04 osobnym commitem.

**L-4 (REV-006) — `site/` nie jest w `.gitignore`.**
Dokumentacja każe uruchamiać `uv run mkdocs build` (domyślnie `site/`); katalog
wyjściowy może trafić do commita. *Poprawka:* dopisać `site/` do `.gitignore`.

### Informacyjne (bez rekordu)

- **Skrypty — zachowanie bez zmian.** `git diff -w scripts/` pokazuje tylko
  zawijanie, cudzysłowy w f-stringach i `TEMPLATE = r"""`. AST obu plików jest
  identyczny z `HEAD` (`ast.dump` równe). Jedyna sekwencja z backslashem w
  `TEMPLATE` to `\s` (nieprawidłowa ucieczka, więc wartość jest ta sama).
  `build()` starej i nowej wersji daje identyczny wynik (64 061 znaków).
- **ruff 0.17 formatuje bloki kodu w Markdown.** `ruff format --check .` obejmuje
  34 pliki, w tym `docs/*.md`, `AGENTS.md`, `.agent/**` (katalog `.agent` nie jest
  w `extend-exclude`, inaczej niż `.agents`). Na razie bez błędów; warto wiedzieć
  przy merge'u `docs/intents.md` i przy pisaniu rekordów zmian z blokami Pythona.
- mypy (strict) obejmuje tylko `services/`; `scripts/` byłyby czerwone w strict
  (gołe `dict`). Świadome i opisane w `progress.md`.
- `StarletteDeprecationWarning` (`starlette.testclient` + `httpx`): jeśli SH-05
  włączy `-W error`, testy padną. Do decyzji w SH-05/MIG-02 (zgodnie z evidence).
- `env.example` (legacy) leży w roocie, a `docs/installation.md` zapowiada
  `.env.example` w SH-10 — dwa podobne pliki mogą mylić; do uprzątnięcia w SH-10.
- Testy `/health`: behawioralne, asercje na kodzie HTTP i treści odpowiedzi,
  przez publiczne `create_app()`; brak testowania szczegółów implementacji.
  Głębokość adekwatna do ryzyk z planu (niski wpływ). `docs/testing-strategy.md`
  jeszcze nie istnieje (SH-07) — luka znana i zapisana w planie.
- `uv_build>=0.12,<0.13`: `uv build --all-packages` buduje sdist i wheel obu
  serwisów; nazwy modułów wykrywane automatycznie (`bot_core`, `mock_bank`).
- Port 8000/8001 zgodny z ADR 0001 §6.

## Dowody (uruchomione przez recenzenta)

| Kontrola | Komenda | Wynik |
|---|---|---|
| Lock aktualny | `uv lock --check` | Resolved 73 packages |
| Sync z locka | `uv sync --locked` | OK |
| Lint | `uv run ruff check .` | All checks passed (pliki: `scripts/`, `services/`, `pyproject.toml`) |
| Format | `uv run ruff format --check .` | 34 files already formatted |
| Typy | `uv run mypy` | no issues in 6 source files |
| Testy | `uv run pytest -q` | 2 passed, 1 warning (Starlette deprecation) |
| Świeży klon (symulacja) | kopia `pyproject.toml`, `.python-version`, `uv.lock`, `services/`, `scripts/` do scratchpadu; `uv sync --locked --offline`, ruff, mypy, pytest | wszystko zielone |
| Build | `uv build --offline --all-packages` (kopia) | 2× sdist + 2× wheel |
| Start | `uv run --package mock-bank uvicorn mock_bank.main:app --port 8011` + curl | `/health` 200 `{"status":"ok","service":"mock-bank"}`, `/docs` 200 |
| Glob `voice/*` | kopia + `voice/gateway/README.md` → `uv lock --check` | błąd „missing a pyproject.toml” (M-2) |
| Nowy członek bez wpisu w root | kopia + `voice/el` z `pyproject.toml` → `uv sync`, `import el` | `ModuleNotFoundError` (zgodne z dokumentacją) |
| Merge datasets | `ruff check/format --check --config pyproject.toml` na `SimplyBot-datasets/datasets` | 6 błędów, 2 pliki do formatu (M-1) |
| Skrypty | AST `HEAD` vs drzewo; `build()` stara vs nowa | identyczne |

Niewykonane: `mkdocs build` (powtórzone tylko przez autora w evidence),
Gitleaks (lokalnie niedostępny; SH-05), test na Linuksie/CI (SH-05).

## Bezpieczeństwo i prywatność

- `uv.lock`: źródła tylko `files.pythonhosted.org` + `editable`/`virtual` dla
  członków workspace'u; brak prywatnych indeksów i URL-i z tokenami.
- Kod serwisów: brak konfiguracji, sekretów, logowania danych; `/health` zwraca
  wyłącznie stałe. Nie czytano plików `.env*`.
- Zmiana nie dodaje telemetrii ani zewnętrznych połączeń. Sentry nieobecne —
  luka gotowości produkcyjnej znana z AGENTS.md, poza zakresem MIG-01.
- Ryzyko łańcucha dostaw: REV-004; ryzyko deployu z PR w przykładzie README: REV-003.

## Wpływ na drugi worktree (`feat/intent-datasets`)

- Konflikt treści: brak — MIG-01 nie dotyka `docs/intents.md` ani `datasets/`;
  `docs/development.md` tylko wymienia `docs/intents.md` jako plik kanoniczny.
- Konflikt narzędzi: tak — M-1 (ruff na `datasets/*.py`) oraz formatowanie
  Markdown przez ruff (info).
- `datasets/` nie pasuje do globu workspace'u — dobrze, pliki bez
  `pyproject.toml` nie złamią uv.

## Gotowość pod CI (SH-05)

Sekwencja gotowa do przeniesienia: `uv sync --locked`, `uv run ruff check .`,
`uv run ruff format --check .`, `uv run mypy`, `uv run pytest`,
`uv build --all-packages` (krok „build”), plus Gitleaks. Warunki: rozwiązane
REV-001 przed merge'em datasets, decyzja o ostrzeżeniu Starlette i o
uruchamianiu walidatora datasets.
