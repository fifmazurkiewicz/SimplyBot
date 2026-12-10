# Decyzje po niezależnym review

| Ustalenie | Decyzja | Weryfikacja |
|---|---|---|
| Utrata pierwotnego pytania po kontrpytaniu | Fix now | zachowanie pending i ochrona przed zastąpieniem pytaniem pobocznym, test ATM → katalog → wybór |
| Dublowanie katalogu #228 | Fix now | rebase na a8dadbd, wspólne is_catalog_question, catalog_names i responder; zestaw test_product_catalog_intent |
| Potwierdzenie ASR i zapętlenie poprawnego słowa | Fix now | test potwierdzenia po „przegląd” i osobny test niskiej pewności po poprawce |
| Historia w Gemini i flaga clarification_needed w ask | Fix now | filtrowanie live_speech, test limitów i rzeczywistego endpointu ask |
| Debug oraz klasyfikator przerwania operacji | Fix now | jedna klasyfikacja ostatniej wiadomości; wyjątek dla przerwania operacji udokumentowany w D-112 i instalacji |
