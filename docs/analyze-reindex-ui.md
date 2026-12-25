# „Analizuj i reindeksuj” — UI w SimplyBocie

Status: zaimplementowane wg kontraktu Raggera (PR #303/#304); proxy opisane w [api-reference](api-reference.md).
Testy działają na atrapie w bot-core; z prawdziwym Raggerem i LLM trybu jeszcze nie uruchamiano.

## Rola: Asystent porządkowania danych

Tryb to pomocnik, nie automat z regułami. Asystent mówi, co znalazł w dokumentach grupy,
proponuje, dopytuje i doradza. Decyzje podejmuje człowiek: bez akceptacji planu nic nie jest
przetwarzane, a bez „Opublikuj” nic nie zmienia się w wyszukiwaniu.

Ton:

- najpierw co widzi (konkret: dokument, strona), potem propozycja z krótkim powodem, potem pytanie;
- jedno pytanie naraz, prostym językiem, bez „chunków” i „embeddingów”;
- niepewność nazwana wprost („nie jestem pewien, czy…”);
- rekomendacja oznaczona, ale niewybrana z góry.

## Przykładowy dialog (dane zmyślone)

> **Asystent:** Przejrzałem 4 dokumenty grupy. Dwa cenniki opisują to samo konto, ale różnią się
> opłatą za wypłatę z bankomatu (s. 2 i s. 3). Który obowiązuje?
> `[Nowszy, z 2026 (polecane)]` `[Starszy]` `[Oba, z datami]`
>
> **Użytkownik:** Nowszy, starszy zostaw jako archiwalny.
>
> **Asystent:** Dobrze. Tabele opłat proponuję zapisać też jako pojedyncze zdania, żeby łatwiej
> było znaleźć konkretną kwotę. Czy tak zrobić?
> `[Tak (polecane)]` `[Nie, zostaw same tabele]`

## Przebieg na ekranie

1. **Start.** Przycisk „Analizuj i reindeksuj” na karcie grupy w „Moje grupy” — tylko właściciel i admin.
2. **Rozmowa.** Panel czatu. Propozycje asystenta to przyciski przyjmowane jednym kliknięciem;
   pole wolnego tekstu jest zawsze dostępne.
3. **Plan i koszt.** Lista ustaleń, liczba dokumentów, koszt i czas, zdanie „dotyczy całej grupy”.
   Dopiero przycisk akceptacji z kwotą uruchamia przetwarzanie.
4. **Przetwarzanie.** Status i postęp (polling).
5. **Przegląd.** Notatki/fragmenty (produkt, typ, źródło ze stroną, flagi), filtry „tylko oflagowane”
   i „tylko zmienione”, porównanie oryginału ze zmianą (niżej),
   edycja, akceptuj/odrzuć, komentarz „popraw” do asystenta.
6. **Publikacja lub wycofanie** — oba z potwierdzeniem; wycofanie przywraca tryb domyślny.

Zwykły upload działa bez zmian.

## Porównanie oryginału ze zmianą (D-155)

Każda pozycja ma dwie kolumny: „Oryginał” (`source.original_text`, strona i
`source.original_chunk_ids`) oraz „Po zmianie” (`text`). Gdy się nie mieszczą, stoją jedna pod drugą.
Usunięte słowa są przekreślone po lewej, dodane podkreślone po prawej; oba mają też opis dla czytników
ekranu. Etykieta: „bez zmian” (różnice tylko w odstępach też), „zmieniona”, „nowa” (brak oryginału),
„usunięta” (pusta treść). Przy ręcznej edycji porównanie liczy się ze szkicu na żywo. Diff liczy
przeglądarka (`ui/src/wordDiff.ts`, bez zależności); dla bardzo długich tekstów pokazuje oba bez
podświetlenia. Fragmenty pominięte w całości (`source_dropped`) są nadal tylko na liście z powodem.

## Analiza pojedynczego dokumentu

Ten sam asystent, uruchamiany ręcznie na wybranym dokumencie w „Dokumenty grupy” (właściciel i
admin). Dwie kolumny: po lewej rozmowa, po prawej treść, która pójdzie do indeksu. Na wąskim
ekranie kolumny przechodzą w dwie zakładki.

- Zmiany asystenta pojawiają się na żywo, oznaczone tekstem i kolorem: dodane, usunięte, zmienione.
- Każdą zmianę można przyjąć, odrzucić, poprawić ręcznie i cofnąć — po zakończeniu przetwarzania
  (w trakcie widok jest tylko do odczytu, tak wymaga kontrakt).
- Ręczna edycja człowieka nie może zostać po cichu nadpisana przez asystenta.
- Po zakończeniu: podgląd, „Opublikuj” (reindeksacja tylko tego dokumentu), „Wycofaj” do wersji ze
  starego trybu.

Przykładowy dialog (dane zmyślone):

> **Asystent:** W tym cenniku tabela na s. 2 ma opłaty bez nazwy konta w wierszach. Dopisuję
> „Konto Testowe” do każdego wiersza — zmiany widać po prawej. Czy to właściwe konto?
> `[Tak (polecane)]` `[Inne konto]`
>
> **Użytkownik:** Tak, ale nie ruszaj przypisów.
>
> **Asystent:** Dobrze, przypisy zostają bez zmian.

## Dostępność

Rozmowa w regionie `role="log"`, propozycje jako zwykłe przyciski obsługiwane klawiaturą, po odpowiedzi
focus wraca do pola tekstu, błędy w `role="alert"`, postęp w `role="status"`, cele min. 44 px.
