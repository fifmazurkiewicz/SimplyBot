# Decyzje wykonawcze

- Zachować intencje i sześciopolowy schema v1; zmiana trasy nie zmienia klasy.
- Auth pozostaje nazwą kolumny, definicja: wymaga persony, bez uwierzytelniania
  rozmówcy. Wiedza/meta/eskalacja nie odczytują danych persony.
- Test unittest przenosimy do datasets/tests/test_validate.py: pytest zbiera go
  natywnie. Bez nowego frameworka, modułu aplikacji albo zmiany services/.
- PyYAML dodajemy do dev roota, lock przez uv; walidator nadal uruchamialny
  samodzielnie z --no-project --with pyyaml.
- Historyczne zapisy zachowujemy w kontekście jako historię. Aktualny postęp
  wyłącznie w progress.md, po nim pochodna tablica.
- Q-DS-02 zamknięte D-84, usunięte z otwartej listy; inne Q-DS z rekomendacjami,
  bez samowolnego utrwalania polityki. D-79/80 stosujemy na polecenie koordynatora.
