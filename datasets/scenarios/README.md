# Scenariusze EVAL-01

Sześć manualnych scenariuszy, gotowych do adaptacji przez EVAL-02.
To specyfikacje oczekiwań, nie wykonane rozmowy. Persona określa stan danych
w mock-banku, nie scenariusz przekazywany LLM. Nazwy i końcówki są fikcyjne;
przed wykonaniem należy powiązać je z seedem MB-01 (seed poza tym zadaniem).
Nie zakładamy obecności poniższych identyfikatorów w aktualnej bazie.

Przed każdym przebiegiem odtworzyć seed; wybrać personę w UI (D-15/28/66/71).
Do promptu bota trafiają tylko zamaskowane wyniki narzędzi. Nie ma weryfikacji
PIN/hasłem. Potwierdzenie zmian stanu obowiązuje niezależnie od braku auth.
KnowledgeClient tylko w knowledge (D-84), w MVP FakeKnowledgeClient (D-85).
Bez zewnętrznego Raggera w MVP. Action/meta/escalation nie wywołują wiedzy.
Zapytanie do klienta wiedzy jest samodzielne, po redakcji PII, bez historii;
no_evidence/unavailable oznacza brak zgadywania, jedna próba bez retry (D-79).
Mutacja: LLM wybiera tylko prepare, bot-core renderuje effect i w całości
wypowiada pytanie; zgoda musi paść w kolejnej turze. Commit wykonuje wyłącznie
maszyna stanów; confirmation_id nigdy w prompcie. Przerwanie lub zmiana tematu
nie uprawnia do commit. Odczyty bez prepare/commit. Obiekty identyfikują opaque
card_ref/account_ref, nie końcówki podane w wypowiedzi (ADR §4).
A-26/A-27 są atomowymi narzędziami złożonymi protective_lock.
Niepewny commit: jedno sprawdzenie statusu, bez ponowienia mutacji i bez
zapewnienia o sukcesie/niepowodzeniu, jeśli wynik nadal nieznany.
Eskalacja oznacza koniec rozmowy i zapis w podglądzie, nie rzeczywisty telefon
przekazany pracownikowi (D-46). Warianty błędów uruchamiać osobno od happy path.

| ID | Plik | Pokrycie |
|---|---|---|
| SC-01 | 01-lost-card.md | utrata karty, wybór, potwierdzenie, odmowa, własność |
| SC-02 | 02-login.md | blokada dostępu, reset hasła, błąd narzędzia |
| SC-03 | 03-fees.md | RAG/TOiP, brak źródła, timeout, brak fikcyjnej ceny |
| SC-04 | 04-fraud.md | oszustwo, zgoda na blokady, eskalacja, brak sekretów |
| SC-05 | 05-unclear.md | dopytanie max 2×, eskalacja, brak akcji ze zgadywania |
| SC-06 | 06-balance.md | saldo rachunku, odczyt A-10, bez mutacji |

Wynik wykonania: wersja bota i datasetu, wybrana persona/seed, ID scenariusza,
wariant, zanonimizowany transkrypt, narzędzia i zmiany stanu, źródła RAG,
PASS/FAIL każdego kryterium. Nie zapisywać sekretów ani pełnych danych kont.
Nie zaliczać samej deklaracji bota bez sprawdzenia stanu/mock wyniku.
Otwarte Q-DS-xx z docs/intents.md są ograniczeniami kontraktu, nie błędami modelu.
