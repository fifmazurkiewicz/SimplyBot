# Dowody CORE-16

- TDD red przed implementacją: 3 failed, 10 passed, 30 subtests; lista odrzucona, stary tag akceptowany, korpus 150 zamiast 160.
- Green po implementacji: 13 passed, 30 subtests (rzeczywiste CLI subprocess, bez sieci).
- Pełne pytest: 62 passed, 30 subtests, jedno znane StarletteDeprecationWarning.
- ruff check: All checks passed; mypy: 38 plików bez błędów.
- validate.py: Rows: 160; intents: 15; errors: 0; 8 security_refusal; 10 multi_intent.
- Zmiany: datasets/intents (korpus, README, walidator), testy CLI, docs/intents, roadmap i kontekst zmiany. Bez services, sekretów, narzędzi bankowych i płatnych API.

## Regresje (behavioral-tests)
| Test | Zachowanie | Łapana regresja / zmiana powodująca fail |
|---|---|---|
| versioned_corpus_matches_catalog_and_distribution | 150 single + 10 multi; 8 odmów w gold | usunięcie odmowy lub powrót policy_pending, zgubiona lista thanks/goodbye |
| multi_intent_accepts_both_orders_and_flat_slots | kolejność obojętna, sloty obu potrzeb akceptowane | obsługa tylko pierwszej intencji lub liczenie etykiet jako tur |
| malformed_multi_intent_lists_are_rejected | tylko ≥2 unikalne P0 | wyłączenie kontroli pustych, powtórzeń, typów lub katalogu |
| multi_intent_rejects_secret_unrelated_and_invalid_slots | brak sekretów, obcych slotów i złych typów | akceptacja wszystkich slotów w multi |
| obsolete_policy_pending_tag_is_rejected | zamknięta polityka D-91 | przywrócenie starego tagu |

Istniejące testy unsafe YAML, duplikatów kluczy, ID i typów nadal zielone.
Testy nie dowodzą bezpieczeństwa odpowiedzi przyszłego bota; to CORE-02/CORE-10.

- Format: 113 files already formatted. Build: wheel + sdist bot-core i mock-bank do /tmp/simplybot-core16-dist.
- Celowe przywrócenie policy_pending w allowliście: test obsolete_policy_pending_tag_is_rejected czerwony (1 failed); zmiana cofnięta, 13 testów/30 podtestów ponownie zielone.
- Dodatkowa regresja wykryta przy review autora: YAML null po zmianie licznika tur dawał traceback. Wzmocniony check_bad potwierdził red; row_count dla wejść innych niż lista = 0, green.

- Git: implementacja 5eedec7, push origin/feat/s1-classifier bez force/merge. gh run list --branch feat/s1-classifier --limit 5 zwróciło pustą listę; workflow ogranicza push do main/rebuild, PR nie tworzono. CI pozostaje nieuruchomione.
