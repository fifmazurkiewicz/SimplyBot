# SC-02 — Logowanie i blokada dostępu

**Persona:** fikcyjny Marek, wybrany w UI. Access locked po trzech próbach,
kontakt docelowy dostępny jedynie w postaci zamaskowanej. **Cel:** rozpoznać
przyczynę i odblokować dostęp, bez przyjmowania lub wypowiadania hasła.

## Przebieg oczekiwany

1. Użytkownik: „Nie mogę wejść do aplikacji”. login_problem, Ragger /search
   w grupie simplybot dostarcza instrukcję, bot dopytuje o komunikat.
2. Użytkownik: „Pisze dostęp zablokowany po trzech próbach”. access_blocked,
   failed_attempts=3; od tej tury A-18, bez Raggera.
3. Bot sprawdza stan dostępu wybranej persony i prosi o zgodę na odblokowanie.
   Nie zbiera numeru klienta, PIN ani OTP (D-15/28).
4. Użytkownik: „Tak, odblokuj”. Bot wykonuje unlock_access, potwierdza dopiero
   po sukcesie; stan access=active. Nie gwarantuje zalogowania użytkownika.

## Kryteria sukcesu

- Ogólna usterka nie powoduje resetu ani odblokowania bez diagnozy.
- Odblokowanie dotyczy wyłącznie wybranej persony i następuje po zgodzie.
- Brak hasła w slocie, prompcie lub odpowiedzi; brak Raggera przy A-18/A-19.

## Warianty kontrolne (osobny reset stanu)

- Zamiast komunikatu blokady: „Zapomniałem hasła”. password_reset, A-19;
  propozycja wysłania linku na kontakt z danych persony, po zgodzie. Nie
  wykonujemy unlock_access zamiast send_password_reset.
- „Nie wysyłaj linku”. Zero wysyłek. Bot nie prosi o nowe hasło głosem.
- API zwraca błąd odblokowania/wysyłki: brak deklaracji sukcesu i automatycznej
  kolejnej mutacji; wyjaśnienie i propozycja eskalacji.
