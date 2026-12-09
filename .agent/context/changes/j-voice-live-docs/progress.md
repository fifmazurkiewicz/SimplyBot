# Faza J · Track A i MIG-08

Plan: sprawdzić konfigurację bez ujawniania wartości, zweryfikować komunikaty z UI, uruchomić własny gateway i krótki smoke PL, zaktualizować instrukcje. Budżet łączny 0,20 USD. Pełne ewaluacje prowadzi właściciel.

Ryzyko wg docs/testing-strategy.md i VoiceCall: pomylenie braku urządzenia z odmową dostępu uniemożliwia użytkownikowi poprawną reakcję (średni wpływ, średnie prawdopodobieństwo). Testy UI obu odmów i poprawnego startu. Użycie usługi bez tokenu (wysoki/średnie) sprawdzają istniejące testy VA-10. Fałszywe zaliczenie ścieżki wiedzy przez stub (wysoki/średnie) wymaga potwierdzenia odpowiedzi Raggera w turze live.

## Wyniki

- Z sieci hosta skonfigurowany Ragger zwrócił HTTP 200 na health.
- Chrome z izolowanym profilem i syntetycznym wejściem PL, UI :15173, gateway :18002, bot-core :18080, osobna baza kont i tymczasowy wspólny token VA-10. Jedno kliknięcie w „Zadzwoń (Track A)”. Logowanie HTTP 200 → ready → sentence → speech_unavailable. Wejście do TTS: 45 znaków. Odebrano 0 bajtów PCM, Debug nie zawierał tury. Odczyt metadanych głosu z ElevenLabs: HTTP 200. Dokładna przyczyna odmowy syntezy nieustalona. Brak kolejnej płatnej próby.
- Koszt szacowany do 0,00225 USD za powitanie przy 0,05 USD/1000 znaków Flash; brak potwierdzenia kwoty na rachunku. Brak tury STT, modelu i wyszukania. Źródło: https://elevenlabs.io/pricing/api .
- VAD: regresja krótkich ramek była czerwona przed poprawką. Test odtworzył także błędną diagnozę braku mikrofonu. Po zmianach 116 testów Python i 8 UI zielonych; mypy 178 plików, typecheck UI i lint zielone. MkDocs zbudowany, dwa zastane ostrzeżenia linków.
- MIG-08 gotowe. Smoke end-to-end PL oraz barge-in na audio live pozostają otwarte. Pełne ewaluacje nie były uruchamiane.
