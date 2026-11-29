# Niezależny implementation-review: CORE-09 (eskalacja), PR #6

Branch: origin/feat/s2-escalation (b027570..5592287), baza feat/s1-persona-flow.
Recenzent: niezależna sesja AI (tylko odczyt; testy w tymczasowym worktree, usuniętym).
Ograniczenia: Graft MCP nie połączył się (CONNECTION_CLOSED), użyto git diff / rg. Testy:
`uv run --all-groups pytest tests/test_escalation.py tests/test_bot_core_turns.py` → 29 passed;
`test_flows_block_card.py` i `test_bank_client.py` nie zbierają się w izolowanym worktree
(brak pakietu mock_bank), więc pełnego zestawu nie uruchomiono. Wyścig i redakcję sprawdzono
własnymi skryptami (nie wchodzą do PR).

## Werdykt: APPROVE PO POPRAWKACH (REV-01, REV-02 przed merge; reszta do decyzji właściciela)

Co działa (zweryfikowane): fraud/suspicious_transaction przy aktywnym flow → `flow_engine.store.clear`
bez commit, brak wywołań `bank.call_tool` po eskalacji; kolejna tura → 409; 2× unclear → trzecia
eskalacja bez Raggera; counter zerowany po tur nie-unclear; GET /v1/escalations → 404 poza local/test
(i tak production nie startuje, `check_startup`).

## Ustalenia

### REV-01 (major) — wyścig tur: eskalacja zostaje cofnięta (`ended=False`)
`turns.py` ścieżki knowledge (`conversation.ended = reply.end_conversation`, ok. l.150–180 w wersji
po zmianie) oraz `continued` (`conversation.ended = continued.end_conversation`) nadpisują flagę
bezwarunkowo. Brak blokady tury na rozmowę; `get_open_conversation` sprawdza `ended` tylko raz przed
strumieniem.
Scenariusz (odtworzony): tura A „ile kosztuje…” czeka na wolny Ragger; tura B „ktoś się podszywa”
eskaluje (`ended=True`, zgłoszenie zapisane); A kończy się i ustawia `ended=False` → rozmowa
„wskrzeszona”, kolejne tury znów przechodzą, w głosie (barge-in) realne. Dodatkowo dwie równoległe
tury fraud/anger zapisują dwa zgłoszenia dla jednej rozmowy (`escalate` nie jest idempotentne).
Poprawka: nigdy nie obniżać `ended` (`conversation.ended = conversation.ended or reply.end_conversation`
lub `if reply.end_conversation: ...`); w `escalate` wczesny return/ idempotencja, gdy `conversation.ended`;
najlepiej `asyncio.Lock` per rozmowa (albo odrzucenie równoległej tury 409). Test: slow knowledge +
równoległy fraud → `ended` zostaje True, jedno zgłoszenie.

### REV-02 (major) — `caller_anger` nie istnieje w katalogu intencji ani w klasyfikatorze
`escalation/policy.py:11` zakłada etykietę `caller_anger`; brak jej w `docs/intents.md`, w CORE-02
(main, feat/s2-sim-caller) i w D-46/roadmapie nie ma definicji „złości”. Test używa wyłącznie
ScriptedClassifier, który sam ją emituje. Skutek: klasyfikator z domkniętym katalogiem nigdy nie
zwróci tej etykiety → ścieżka „złość” jest martwa w produkcji, a roadmapa mówi „Done”. Przy okazji
test `human_agent` (route=escalation) działa tylko dzięki warunkowi `route == "escalation"`.
Poprawka: albo dodać `caller_anger` do `docs/intents.md` (definicja, granice z `complaint`/`human_agent`,
przykłady, kryterium false positive) i do enumu/promptu CORE-02 z testem klasyfikatora, albo
oznaczyć w roadmapie, że anger jest odłożone do CORE-02/03 (wtedy status nie „Done”, tylko część).
Do decyzji właściciela: czy samo „jestem zdenerwowany” ma od razu kończyć rozmowę (D-46 mówi o
koncu rozmowy), czy najpierw deeskalacja.

### REV-03 (minor→major w S2) — false positive „złości” przerywa flow i kończy rozmowę bez progu
`is_hard_interrupt` + `detect_escalation` przyjmują dowolny `caller_anger` bez confidence/progu i bez
potwierdzenia; „co za bzdura, tak, zablokuj kartę” w trakcie potwierdzenia → kasuje flow i kończy
rozmowę. Klasyfikator nie ma jeszcze pola confidence w tym kontrakcie. Poprawka: przy braku progu
zapisać decyzję w `decisions.md` (akceptowane ryzyko: złość = koniec), dodać test negatywny (ostra
fraza + prośba o akcję nie powinna eskalować, jeśli tak zdecydowano) i re-evaluation trigger przy CORE-02
confidence.

### REV-04 (minor) — kompletność redakcji PII w transkrypcie (zmierzone na `redact_for_search`)
Zachowuje się dobrze: PESEL, e-mail, telefon (z spacjami/myślnikami), IBAN z/bez spacji, NRB ciągły,
PAN (zostaje `*last4`), „PIN/CVV + liczba” → `[ukryte]`. Luki:
- „kod 4821”, samo „1234” (odpowiedź na pytanie bota) nie jest redagowane;
- PESEL ze spacjami „440 514 013 59” → `[telefon]` (nie wycieka, zła etykieta);
- spacjowany NRB (26 cyfr) → `*[telefon]` (nie wycieka, ale ślad);
- imię, nazwisko, adres, data urodzenia nie są redagowane (nie ma NER), a transkrypt trafi do admina (CORE-12).
Test sprawdza tylko PESEL/e-mail/telefon; brak testów PAN, NRB, IBAN, PIN, mimo że zadanie wprost to
wymieniało. Poprawka: dodać test parametryczny z tymi przypadkami + udokumentować granicę (imiona/adresy
poza zakresem do CORE-10); rozważyć redakcję „kod/kod PIN/numer” + 3–8 cyfr.

### REV-05 (minor) — GET /v1/escalations: poprawny, ale test nie obejmuje HTTP i brak auth
Gate `environment in ("local","test")` zwraca 404 (dobrze), lecz test wywołuje funkcję handlera
bezpośrednio, bo `create_app(production)` nie wstaje; w local/test endpoint jest bez uwierzytelnienia
i zwraca pełne transkrypty wszystkich rozmów (dozwolone w D-83 dev). Ryzyko jest akceptowalne, o ile
CORE-14 doda auth przed jakimkolwiek wdrożeniem; zapisać w review-decisions jako re-evaluation
trigger (CORE-14/CORE-12). Dodatkowo `app.state.settings` dodane w main.py — wystarczy.

### REV-06 (minor) — martwy i zdublowany kod
`turns.py`: blok `if routed.end_conversation and routed.escalation_reason: escalation_store.create(...)`
po `dispatch` jest nieosiągalny dla route=escalation (przechwytuje go wcześniej `detect_escalation`),
a `router.dispatch` ma własną gałąź escalation. Dwie ścieżki zapisu zgłoszenia. Poprawka: usunąć blok
`create` z turns lub dispatch, zostawić jedną ścieżkę (`escalate`). `escalate` wymusza też
`Classification(route="escalation")`, więc `final.intent` = fraud_report, route=escalation (zgodne z testami).

### REV-07 (minor) — dodatkowy `classify` na każdą turę z aktywnym flow
`run_turn` woła `classifier.classify` przy każdym turnie z aktywnym flow, tylko żeby wykryć twardy
sygnał. Ze stubem OK; z OpenRouter (CORE-02) to dodatkowy koszt/latencja LLM w turach tak/nie, a błąd
klasyfikatora jest połykany do FALLBACK i flow idzie dalej (fraud przy awarii klasyfikatora
= brak eskalacji; trwa commit z potwierdzenia). Poprawka (przy podłączeniu CORE-02): zdecydować
(ADR/decisions) o kosztach i fail-open vs fail-closed dla peek; dodać test awarii klasyfikatora.

### REV-08 (minor) — licznik niezrozumień
Resetuje się tylko w ścieżce classify; tury obsłużone przez aktywny flow go nie zerują ani nie
zwiększają (akceptowalne, ale nieudokumentowane). Brak testu resetu (unclear, unclear→normalna tura→unclear
nie eskaluje) — zachowanie sprawdzone ręcznie (count 2 → 0), brak testu regresji. Brak ochrony
przed wyścigiem poza REV-01 (inkrement jest atomowy w jednej pętli zdarzeń).

### REV-09 (minor) — proces/dokumentacja
- `docs/roadmap.md` CORE-09 = Done z „REV APPROVE” oparte na własnym `implementation-review.md`
  autora; niezależny review (ten dokument) powinien poprzedzić Done. Do czasu REV-01/02 wersja „Done”
  jest zawyżona.
- `docs/intents.md` mówi, że `fraud_report`/`suspicious_transaction` robią blokady (A-26/A-27) i
  dopiero potem eskalację; PR eskaluje bez narzędzi, bo MB-02 nie istnieje. To zgodne z
  vision.md:77 („natychmiastowa eskalacja”), ale warto jedną linią w roadmapie/decyzji: protective_lock
  przy fraudzie dopiero w MB-02.
- Brak dowodu na „flow wyczyszczony w store”: test sprawdza tylko 409 (ended), nie
  `flow_engine.store.get(...) is None`.
- Testy dowodzą: fraud bez narzędzi, 2× unclear, redakcja PESEL/e-mail/tel, 404 funkcji. Nie dowodzą:
  wyścigu, resetu licznika, PAN/NRB/IBAN/PIN, anger z prawdziwego klasyfikatora.

## Zgodność z celem
Fraud przerywa flow bez commit i bez dalszych akcji bankowych: tak (zweryfikowane). Redakcja: częściowo
(REV-04). Dostęp GET: nie jest publiczny poza local/test (REV-05). Licznik: poprawny w jednej turze,
wyścig REV-01. Złość: nie do zweryfikowania w produkcji (REV-02/03).
