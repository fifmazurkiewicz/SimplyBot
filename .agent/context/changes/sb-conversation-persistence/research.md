# Research

- `services/bot-core/src/bot_core/conversations.py` trzyma maksymalnie 1000 rozmów i
  200 linii transcriptu; nagranie to surowe `bytes` + media type.
- `create_app()` tworzy nowy `ConversationStore()` przy każdym starcie.
- API admina ma już `DELETE /v1/admin/conversations/{id}` i kaskadowo usuwa eskalację
  oraz flow.
- Retencja D-108 jest uruchamiana przy create/read/list i ręcznie przez admina;
  obecnie transkrypt/Debug ma 90 dni, audio 30 dni.
- Testy używają `tmp_path` dla bazy kont, dlatego baza rozmów także musi być izolowana.
- Graft został zbudowany dla bazowego `origin/main`; mapa wykazała połączenia store z
  routerami, `turns.py`, retencją, CLI i testami.

## Ryzyka zmiany

| ID | Scenariusz | Wpływ | Prawd. | Głębokość | Źródło |
|---|---|---|---|---|---|
| R-17 | wygasła rozmowa lub nagranie pozostaje dostępne | wysoki | średnie | integracja API + store | `docs/testing-strategy.md`, D-108 |
| R-18 | operacje właściciela ujawniają cudzą rozmowę | wysoki | niskie | zachowanie istniejących testów API | `docs/testing-strategy.md`, D-83 |
| R-25 | restart usuwa rozmowę, Debug lub nagranie | wysoki | wysokie (obecny błąd) | integracja store i API przez dwie aplikacje | wymaganie SB-conversation-persistence |
| R-26 | złośliwe lub uszkodzone dane trwałe wykonują kod przy odczycie | wysoki | niskie | JSON, bez pickle; test bezpośredniego odczytu | granica danych lokalnych / AGENTS.md |

Oceny są szkicem i nie obniżają wymaganej głębokości testów.
