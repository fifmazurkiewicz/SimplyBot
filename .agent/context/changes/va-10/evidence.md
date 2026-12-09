| Test | Zachowanie | Wykrywana regresja |
|---|---|---|
| test_voice_requires_gateway_on_each_operation | 403 przy braku lub błędnym sekrecie i przy Origin/Sec-Fetch; czat działa | usunięcie kontroli na ustawieniach, utworzeniu rozmowy, turze lub nagraniu |
| test_token_alone_cannot_read_account_settings | 200 z sesją, 401 bez sesji | zastąpienie sesji sekretem |
| test_production_voice_fails_closed_without_secret | 403 przy pustej konfiguracji | włączenie trybu lokalnego w produkcji |
| test_greeting_and_one_turn_reach_caller_as_text_and_audio | wywołania HTTP zawierają sekret, cookie i CSRF | pominięcie nagłówka przez gateway |
