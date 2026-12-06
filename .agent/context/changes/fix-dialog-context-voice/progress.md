# fix-dialog-context-voice — progress

## 1. Kontekst dialogu (D-104)
- Przyczyna: klasyfikator dostaje samo `text` (bez historii), a po dopytaniu bota nic nie pamiętało pytania →
  „karta debetowa” = `unclear` → „Nie zrozumiałem…”; „aha” tak samo.
- Zmiana: `Conversation.pending_clarification`; krótka odpowiedź łączona z pytaniem i klasyfikowana ponownie;
  wtrącenia (aha/ok) → `responder.acknowledge`. Testy: `tests/test_dialog_context.py` (7 scenariuszy wielotur).
- Powtórka pytania → timeout wiedzy: naprawione w PR #209 (D-103).

## 2. Głos Track A
(w toku)
