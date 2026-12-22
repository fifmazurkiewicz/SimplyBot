# Katalog produktów PKO BP — SimplyBot × Ragger

> **Kanoniczna wersja:** ten plik (`docs/products-catalog.md`)  
> **Korpus:** indeks `ragger-local`, grupa ACL `simplybot` (127 dokumentów, stan 2026-12-01)  
> **Źródła danych:** SQLite (`ragger.db`) + Qdrant `ragger_chunks_v1`, manifest `Ragger/bench/corpus/manifest.yaml`, lista `.local/indexed-corpus-questions.md`, smoke `/v1/search`.

Katalog służy botowi i zespołowi RAG: mapuje **nazwę handlową** → **dokument TOiP/regulamin** i podpowiada, jak zawężać `safe_query` / sloty, żeby nie mieszać np. konta dla młodych z rachunkiem walutowym.

**Uwaga (D-118, ADR 0002):** listy `doc_id`/plików poniżej są tylko dokumentacją korpusu. Kod nie używa ich do dopasowania; trafienia łączy z produktem po treści odpowiedzi `/v1/search` (`markers` w `products.json`).

Powiązanie w repo Ragger: ten sam katalog (kopia / odnośnik do SimplyBot `docs/products-catalog.md`).

---

## Lista produktów w rozmowie (D-111)

Intencja `product_catalog` odpowiada listą nazw handlowych z `products.json` (typy ROR, oszczędnościowy, karta, kredyt; pogrupowane: konta / karty / kredyty i pożyczki; bez ogólnej „karty debetowej” i lokat), bez Raggera i LLM. Dodanie produktu do `products.json` automatycznie zmienia listę.

---

## Jak czytać wpisy

| Pole | Znaczenie |
|------|-----------|
| **product_id** | Stabilny identyfikator do slotu sesji (propozycja CORE) |
| **Typ** | ROR / oszczędnościowy / walutowy / karta / kredyt / ubezpieczenie / inwestycje / kanał |
| **Dokumenty** | `doc_id` (8 znaków), status ingestu, liczba chunków, nazwa pliku PDF |
| **W taryfie** | 1–3 zdania — co ten PDF faktycznie reguluje |
| **Kolizje** | Inne PDF-y z podobnym słownictem (przelew, rachunek, opłata) |

**Uwaga o tytułach w API:** w `/v1/search` pole `title` to najczęściej **slug pliku**, nie pełna nazwa z manifestu (np. brak „Tabela nr 5 PKO Konto dla Młodych” w metadanych trafienia).

---

## Produkty w korpusie (`simplybot`)

Liczba wpisów katalogowych: **33**.

### `pko_konto_za_zero` — PKO Konto za Zero

- **Typ:** ROR
- **Aliasy potoczne:** konto za zero, za zero, konto 0 zł, konto osobiste zero
- **Dokumenty (indeks):**
  - `adebaa01` · completed · 22 chunków · `02-dzial-i-pko-konto-za-zero.pdf` · 02-dzial-i-pko-konto-za-zero
  - `3c720a84` · completed · 22 chunków · `02-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej Tabela nr 1
- **W taryfie:** Tabela nr 1 TOiP: opłaty za prowadzenie ROR, karty debetowej, przelewy krajowe/wewnętrzne, bankomaty, BLIK.
- **Kolizje:** Dwa osobne PDF-y o numerze 02 (osobny plik „pko-konto-za-zero” i pełny slug działu I) — retrieval bez product_id losuje między nimi.

### `pko_konto_bez_granic` — PKO Konto bez Granic

- **Typ:** ROR
- **Aliasy potoczne:** bez granic, konto bez granic
- **Dokumenty (indeks):**
  - `6bbe81c9` · completed · 17 chunków · `03-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej Tabela nr 2
- **W taryfie:** Tabela nr 2: ROR z pakietem usług zagranicznych (przelewy, karty, opłaty za granicą).
- **Kolizje:** Wspólny szablon tytułu „dział I rachunki…” jak pozostałe tabele 03–07 — embeddingi przelewów są blisko siebie.

### `konto_aurum` — Konto Aurum

- **Typ:** ROR
- **Aliasy potoczne:** aurum, konto aurum
- **Dokumenty (indeks):**
  - `b3467c48` · completed · 19 chunków · `04-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej Tabela nr 3
- **W taryfie:** Tabela nr 3: opłaty ROR segmentu premium (Aurum), karty, przelewy, usługi dodatkowe.

### `platinium_ii` — Platinium II

- **Typ:** ROR
- **Aliasy potoczne:** platinium, platinum, konto platinium
- **Dokumenty (indeks):**
  - `5e45f73e` · completed · 19 chunków · `05-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej Tabela nr 4
- **W taryfie:** Tabela nr 4: opłaty ROR Platinium II.

### `pko_konto_dla_mlodych` — PKO Konto dla Młodych

- **Typ:** ROR
- **Aliasy potoczne:** konto dla młodych, konto mlodych, dla młodych, konto studenckie, konto studenta, młodych
- **Dokumenty (indeks):**
  - `28834b04` · completed · 20 chunków · `06-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej Tabela nr 5
- **W taryfie:** Tabela nr 5: opłaty ROR dla młodych (wiek/oferta), w tym przelewy krajowe, karta debetowa, bankomaty.
- **Kolizje:** Przy zapytaniu „przelew krajowy” bez produktu top trafienia to często **02 (Za Zero)** lub **08 (walutowe)** zamiast **06**.

### `konto_dziecka` — PKO Konto Dziecka

- **Typ:** ROR
- **Aliasy potoczne:** konto dziecka, konto dla dziecka, pko konto dziecka
- **Dokumenty (indeks):**
  - `af1653f8` · completed · 4 chunków · `07-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej Tabela nr 6
  - `1c56d898` · completed · 2 chunków · `25-dzial-v-karta-debetowa-do-pko-konta-dziecka.pdf` · Dział V. Karta debetowa do PKO Konta-Dziecka
- **W taryfie:** Tabela nr 6 TOiP + karta debetowa do konta dziecka; regulamin PKO Junior w folderze produkty/karty.
- **Kolizje:** Mylenie z PKO Junior (produkt kartowy) i z „Pierwsze Konto Oszczędnościowe”.

### `rachunek_walutowy_toip` — Rachunki walutowe (TOiP Dział II)

- **Typ:** walutowy
- **Aliasy potoczne:** konto walutowe, rachunek walutowy, konto w euro, konto w dolarach, waluta
- **Dokumenty (indeks):**
  - `2b77c2a5` · completed · 2 chunków · `08-dzial-ii-rachunki-oszczednosciowe-platne-na-zadanie-rachu` · Dział II. Rachunki oszczędnościowe płatne na żądanie (rachunki walutowe) w walutach wymienialnych
  - `f1af967d` · completed · 4 chunków · `38-czesc-vii-przelewy-zagraniczne-walutowe.pdf` · Część VII. Przelewy zagraniczne/walutowe
  - `0872945c` · completed · 5 chunków · `17-dzial-iii-rachunek-walutowy-adm-oferowany-do-30-pazdziern` · Dział III. Rachunek walutowy Adm. (oferowany do 30 października 2014 r.)
  - `30e0c79a` · completed · 22 chunków · `24-zasady-i-terminy-kapitalizacji-na-rachunkach-i-kredytach-` · Zasady i terminy kapitalizacji na rachunkach i kredytach w walutach obcych w PKO Banku Polskim S.A.
- **W taryfie:** Opłaty za rachunki w walutach wymienialnych oraz przelewy zagraniczne/walutowe (nie mylić z ROR w PLN).
- **Kolizje:** Słowo „przelew” w pytaniu bez `product_id` silnie ciągnie Dział II i cz. VII — stąd cytaty 08 zamiast 06.

### `rachunek_oszczednosciowy_plus` — Rachunek Oszczędnościowy PLUS

- **Typ:** oszczędnościowy
- **Aliasy potoczne:** konto oszczędnościowe plus, oszczędnościowy plus, rachunek oszczędnościowy
- **Dokumenty (indeks):**
  - `c19b7e69` · completed · 3 chunków · `09-dzial-iii-rachunek-oszczednosciowy-plus.pdf` · Dział III. Rachunek Oszczędnościowy Plus
  - `9dae115b` · completed · 8 chunków · `konto-oszczednosciowe--dokument-dotyczacy-oplat-rachunek-osz` · Dokument dotyczący opłat Rachunek Oszczędnościowy PLUS
- **W taryfie:** Opłaty za rachunek oszczędnościowy (nie ROR); domyślny target `safe_query` w bot-core dziś.
- **Kolizje:** `safe_query` dla `fees_question` domyśla „prowadzenie rachunku oszczędnościowego” — pytania o ROR trafiają tu błędnie.

### `pierwsze_konto_oszczednosciowe` — Pierwsze Konto Oszczędnościowe

- **Typ:** oszczędnościowy
- **Aliasy potoczne:** pierwsze konto oszczędnościowe, konto oszczędnościowe dla dziecka
- **Dokumenty (indeks):**
  - `f62c84e1` · completed · 2 chunków · `10-dzial-iv-pierwsze-konto-oszczednosciowe.pdf` · Dział IV. Pierwsze Konto Oszczędnościowe
  - `36cbb013` · completed · 6 chunków · `konto-oszczednosciowe-dla-dzie--dokument-dotyczacy-oplat-pie` · Dokument dotyczący opłat Pierwsze Konto Oszczędnościowe
- **W taryfie:** Opłaty oszczędnościowe dla dzieci / pierwsze konto oszczędnościowe.

### `podstawowy_rachunek_platniczy` — Podstawowy Rachunek Płatniczy

- **Typ:** ROR
- **Aliasy potoczne:** prp, podstawowy rachunek płatniczy, rachunek podstawowy
- **Dokumenty (indeks):**
  - `5cc8a020` · completed · 10 chunków · `11-dzial-v-podstawowy-rachunek-platniczy.pdf` · Dział V. Podstawowy Rachunek Płatniczy
- **W taryfie:** Opłaty PRP (usługa ustawowa).

### `skarbonka` — Skarbonka

- **Typ:** oszczędnościowy
- **Aliasy potoczne:** skarbonka, cel oszczędzania
- **Dokumenty (indeks):**
  - `0a404d43` · completed · 3 chunków · `13-dzial-vii-skarbonka.pdf` · Dział VII. Skarbonka
- **W taryfie:** Opłaty produktu Skarbonka.

### `konto_inteligo` — Konto Inteligo

- **Typ:** ROR
- **Aliasy potoczne:** inteligo, konto inteligo, inteligo prywatne
- **Dokumenty (indeks):**
  - `eff4e806` · completed · 27 chunków · `43-czesc-i-taryfa-prowizji-i-oplat-bankowych-pko-bp-dla-kont` · Część I. Taryfa prowizji i opłat bankowych PKO BP dla Kont Inteligo Prywatnych (indywidualnych i wsp
  - `07dd7839` · completed · 31 chunków · `44-czesc-ii-taryfa-prowizji-i-oplat-bankowych-pko-bp-dla-kon` · Część II. Taryfa prowizji i opłat bankowych PKO BP dla Kont Inteligo Prywatnych (indywidualnych i ws
  - `9f9488cd` · completed · 5 chunków · `15-dzial-ii-rachunki-bankowe-tabela-nr-1.pdf` · Dział II. Rachunki bankowe Tabela nr 1
  - `724a0813` · completed · 7 chunków · `16-dzial-ii-rachunki-bankowe-tabela-nr-2.pdf` · Dział II. Rachunki bankowe Tabela nr 2
- **W taryfie:** Osobna taryfa Inteligo (cz. I przed 11.05.2010, cz. II od 11.05.2010); tabele rachunków bankowych 15–16.
- **Kolizje:** Pytania o „konto” bez nazwy handlowej często trafiają w taryfę Inteligo lub ogólny oszczędnościowy.

### `pko_junior` — PKO Junior (konto + karta debetowa)

- **Typ:** karta
- **Aliasy potoczne:** pko junior, junior, konto junior, karta junior
- **Dokumenty (indeks):**
  - `f5e8c42f` · completed · 35 chunków · `karta-debetowa-dziecka--regulamin-konta-karty-pko-junior-ora` · Regulamin Konta karty PKO Junior oraz karty debetowej PKO Junior
  - `a5f2fb64` · completed · 2 chunków · `22-dzial-ii-karta-debetowa-pko-junior-oferowana-do-dnia-24-w` · Dział II. Karta debetowa PKO Junior oferowana do dnia 24 września 2025 r
  - `9b9fe314` · completed · 4 chunków · `karta-debetowa-dziecka--komunikat-dotyczacy-limitow-dla-kart` · Komunikat dotyczący limitów dla karty debetowej PKO Junior
- **W taryfie:** Regulamin konta i karty PKO Junior, limity, opłaty TOiP dla karty junior.
- **Kolizje:** Odróżnić od „Konto Dziecka” (TOiP tabela 6) i „Konto dla Młodych”.

### `karty_debetowe_toip` — Karty debetowe (TOiP, oferta bieżąca)

- **Typ:** karta
- **Aliasy potoczne:** karta debetowa, debetówka
- **Dokumenty (indeks):**
  - `6f697bc1` · completed · 4 chunków · `21-dzial-i-karty-debetowe-dla-uzytkownikow-w-ofercie.pdf` · Dział I. Karty debetowe dla użytkowników w ofercie
  - `4785706f` · completed · 8 chunków · `14-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty` · Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe w formie tradycyjnej
- **W taryfie:** Wspólne opłaty kart debetowych (wydanie, niewykonanie transakcji, przewalutowanie).
- **Kolizje:** Szczegóły zależą od ROR — potrzebny `product_id` konta.

### `karta_kredytowa_mastercard_platinum` — PKO Mastercard Platinum

- **Typ:** karta
- **Aliasy potoczne:** mastercard platinum, karta platinum, platinum
- **Dokumenty (indeks):**
  - `fc32d252` · completed · 61 chunków · `karta-kredytowa-mastercard-pla--regulamin-wydawania-i-uzywan` · Regulamin wydawania i używania karty kredytowej PKO BP SA dla umów zawartych od 27 czerwca 2025
  - `a48de96d` · completed · 6 chunków · `karta-kredytowa-mastercard-pla--pko-mastercard-platinum-doku` · PKO Mastercard Platinum - dokument dot. opłat
  - `a8bc748a` · completed · 6 chunków · `26-dzial-i-karty-kredytowe-w-ofercie.pdf` · Dział I. Karty kredytowe w ofercie
- **W taryfie:** Regulamin i opłaty karty kredytowej Mastercard Platinum.

### `karta_kredytowa_visa_infinite` — PKO Visa Infinite

- **Typ:** karta
- **Aliasy potoczne:** visa infinite, infinite
- **Dokumenty (indeks):**
  - `0a62ffa1` · completed · 5 chunków · `karta-kredytowa-visa-infinite--dokument-dot-oplat.pdf` · Dokument dot. opłat
- **W taryfie:** Opłaty karty Visa Infinite.

### `karta_kredytowa_przejrzysta` — Przejrzysta karta kredytowa Visa

- **Typ:** karta
- **Aliasy potoczne:** przejrzysta karta, karta przejrzysta
- **Dokumenty (indeks):**
  - `bbedeba2` · completed · 6 chunków · `karta-kredytowa-przejrzysta--dokument-dot-oplat-przejrzysta-` · Dokument dot. opłat - Przejrzysta karta kredytowa ze znakiem Visa
- **W taryfie:** Dokument o opłatach przejrzystej karty kredytowej Visa.

### `pko_plac_pozniej` — PKO Płać Później

- **Typ:** karta
- **Aliasy potoczne:** płać później, plac pozniej, bnpl
- **Dokumenty (indeks):**
  - `70ee77c2` · completed · 26 chunków · `pko-place-pozniej--regulamin-pko-place-pozniej.pdf` · Regulamin PKO Płacę później
- **W taryfie:** Regulamin produktu odroczonych płatności PKO Płać Później.

### `kredyty_konsumpcyjne` — Kredyty konsumpcyjne / pożyczki

- **Typ:** kredyt
- **Aliasy potoczne:** kredyt gotówkowy, pożyczka gotówkowa, kredyt konsumencki
- **Dokumenty (indeks):**
  - `3159e86c` · completed · 5 chunków · `28-dzial-i-kredyty-konsumpcyjne-tabela-nr-1.pdf` · Dział I. Kredyty konsumpcyjne Tabela nr 1
  - `9fefb410` · completed · 2 chunków · `29-dzial-i-kredyty-konsumpcyjne-tabela-nr-2.pdf` · Dział I. Kredyty konsumpcyjne Tabela nr 2
  - `2701a79a` · completed · 2 chunków · `30-dzial-i-kredyty-konsumpcyjne-tabela-nr-3.pdf` · Dział I. Kredyty konsumpcyjne Tabela nr 3
  - `7ff1f1e8` · completed · 3 chunków · `31-dzial-i-kredyty-konsumpcyjne-tabela-nr-4.pdf` · Dział I. Kredyty konsumpcyjne Tabela nr 4
  - `0cd96c47` · completed · 2 chunków · `32-dzial-i-kredyty-konsumpcyjne-tabela-nr-5.pdf` · Dział I. Kredyty konsumpcyjne Tabela nr 5
  - `a09a71b2` · completed · 7 chunków · `35-dzial-iv-kredyty-konsumpcyjne-wycofane-z-oferty.pdf` · Dział IV. Kredyty konsumpcyjne wycofane z oferty
- **W taryfie:** Tabele prowizji i opłat przy kredytach konsumpcyjnych (w tym wycofane).

### `kredyt_hipoteczny` — Kredyt hipoteczny / mieszkaniowy

- **Typ:** kredyt
- **Aliasy potoczne:** kredyt hipoteczny, kredyt na mieszkanie, hipoteka
- **Dokumenty (indeks):**
  - `ae39b784` · completed · 10 chunków · `33-dzial-ii-kredyty-mieszkaniowe-kredyt-konsolidacyjny-pozyc` · Dział II. Kredyty mieszkaniowe, Kredyt konsolidacyjny, Pożyczka hipoteczna i Limit hipoteczny
  - `60b4f22f` · completed · 9 chunków · `kredyt-lub-pozyczka-ze-stala-s--informacje-o-stalej-stopie-p` · Informacje o stałej stopie procentowej (kredyt/pożyczka 5 lat)
- **W taryfie:** Opłaty kredytów mieszkaniowych, konsolidacyjnych, pożyczki hipotecznej.

### `kredyt_konsolidacyjny` — Kredyt konsolidacyjny

- **Typ:** kredyt
- **Aliasy potoczne:** kredyt konsolidacyjny, konsolidacja kredytów, konsolidacja zobowiązań
- **Dokumenty (indeks):**
  - `ae39b784` · completed · 10 chunków · `33-dzial-ii-kredyty-mieszkaniowe-kredyt-konsolidacyjny-pozyc` · Dział II. Kredyty mieszkaniowe, Kredyt konsolidacyjny, Pożyczka hipoteczna i Limit hipoteczny
- **W taryfie:** Opłaty kredytu konsolidacyjnego (wspólny dokument TOiP z kredytami mieszkaniowymi).

### `pozyczka_hipoteczna` — Pożyczka hipoteczna

- **Typ:** kredyt
- **Aliasy potoczne:** pożyczka hipoteczna, pożyczka pod hipotekę
- **Dokumenty (indeks):**
  - `ae39b784` · completed · 10 chunków · `33-dzial-ii-kredyty-mieszkaniowe-kredyt-konsolidacyjny-pozyc` · Dział II. Kredyty mieszkaniowe, Kredyt konsolidacyjny, Pożyczka hipoteczna i Limit hipoteczny
- **W taryfie:** Opłaty pożyczki hipotecznej (wspólny dokument TOiP z kredytami mieszkaniowymi).

### `autolokacja_iv` — Autolokacja IV

- **Typ:** inwestycje
- **Aliasy potoczne:** autolokacja, autolokacja 4
- **Dokumenty (indeks):**
  - `1267ee70` · completed · 86 chunków · `autolokacja-iv--regulamin-swiadczenia-uslug-inwestycyjnych-o` · Regulamin świadczenia usług inwestycyjnych - obowiązujący od 06.03.2026 r.
  - `3467438e` · completed · 22 chunków · `autolokacja-iv--zasady-wpi-autolokacja-iv.pdf` · Zasady WPI Autolokacja IV
  - `8777568c` · completed · 13 chunków · `autolokacja-iv--oprocentowanie-lokaty-w-ramach-autolokacji-i` · Oprocentowanie lokaty w ramach Autolokacji IV
- **W taryfie:** Regulamin usług inwestycyjnych, WPI, oprocentowanie lokaty w programie.

### `akcjomat` — Akcjomat V

- **Typ:** inwestycje
- **Aliasy potoczne:** akcjomat
- **Dokumenty (indeks):**
  - `cc83a9c0` · completed · 23 chunków · `program-inwestycyjny-akcjomat---zasady-wpi-akcjomat-v.pdf` · Zasady WPI Akcjomat V
- **W taryfie:** Zasady programu inwestycyjnego Akcjomat V.

### `pakiet_emerytalny` — Pakiet Emerytalny PKO TFI

- **Typ:** inwestycje
- **Aliasy potoczne:** pakiet emerytalny, ike, ikze
- **Dokumenty (indeks):**
  - `834288a5` · completed · 56 chunków · `pakiet-emerytalny--zasady-wyspecjalizowanego-programu-inwest` · Zasady Wyspecjalizowanego Programu Inwestycyjnego "Pakiet Emerytalny PKO TFI (IKE+IKZE)"
- **W taryfie:** WPI Pakiet Emerytalny (IKE+IKZE).

### `lokaty` — Lokaty terminowe (oprocentowanie)

- **Typ:** oszczędnościowy
- **Aliasy potoczne:** lokata, lokaty, oprocentowanie lokat
- **Dokumenty (indeks):**
  - `91306ca7` · completed · 13 chunków · `22-oprocentowanie-lokat-w-ofercie.pdf` · Oprocentowanie lokat w ofercie
  - `636e008a` · completed · 21 chunków · `23-oprocentowanie-lokat-w-ofercie-w-administrowaniu.pdf` · Oprocentowanie lokat w ofercie w administrowaniu
- **W taryfie:** Stawki oprocentowania lokat w ofercie (samodzielnie i w administrowaniu).

### `ubezpieczenie_pko_dom` — PKO Dom

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ubezpieczenie mieszkania, pko dom, ubezpieczenie domu
- **Dokumenty (indeks):**
  - `8ab6225c` · completed · 25 chunków · `ubezpieczenie-mieszkania-domu--informacje-o-produkcie-pko-do` · Informacje o produkcie PKO Dom umowy zawarte od 13.04.2026 r..
  - `98b5576d` · queued · 0 chunków · `ubezpieczenie-mieszkania-domu--warunki-ubezpieczenia-pko-dom` · Warunki ubezpieczenia PKO Dom umowy zawarte od 13.04.2026 r.
- **W taryfie:** Informacja o produkcie i warunki ubezpieczenia mieszkania/domu PKO Dom.
- **Kolizje:** Warunki w indeksie mogą być `queued` — sprawdź status przed demem.

### `ubezpieczenie_pko_moto` — PKO Moto (OC/AC)

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ubezpieczenie samochodu, oc ac, pko moto, auto
- **Dokumenty (indeks):**
  - `dfa88fea` · completed · 87 chunków · `ubezpieczenie-samochodu-oc-ac--informacja-o-produkcie-ubezpi` · Informacja o produkcie ubezpieczeniowym PKO Moto umowy zawarte od 03.07.2025 r.
  - `f0db43c2` · completed · 208 chunków · `ubezpieczenie-samochodu-oc-ac--warunki-ubezpieczenia-pko-mot` · Warunki Ubezpieczenia PKO Moto umowy zawarte od 29.07.2025 r.
- **W taryfie:** Informacja i warunki ubezpieczenia komunikacyjnego PKO Moto.

### `ubezpieczenie_pko_dziecko` — PKO Dziecko (ubezpieczenie)

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ubezpieczenie dziecka, pko dziecko
- **Dokumenty (indeks):**
  - `09975fe1` · completed · 26 chunków · `ubezpieczenie-dziecka--informacja-o-produkcie-ubezpieczeniow` · Informacja o produkcie ubezpieczeniowym
  - `2b614188` · completed · 25 chunków · `ubezpieczenie-dziecka--regulamin-zawierania-umow-ubezpieczen` · Regulamin zawierania umów ubezpieczenia PKO Dziecko za pośrednictwem PKO Banku Polskiego
  - `e006535d` · parsing · 0 chunków · `ubezpieczenie-dziecka--ogolne-warunki-ubezpieczenia-pdf.pdf` · Ogólne Warunki Ubezpieczenia.pdf
- **W taryfie:** OWU i regulamin ubezpieczenia PKO Dziecko.
- **Kolizje:** Mylić z kontem PKO Junior / Konto Dziecka.

### `ubezpieczenie_na_zycie_karta` — Ubezpieczenie na życie do karty kredytowej

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ubezpieczenie na życie karta
- **Dokumenty (indeks):**
  - `3dea2a01` · completed · 30 chunków · `ubezpieczenie-na-zycie-do-kart--informacja-o-produkcie-ubezp` · Informacja o produkcie ubezpieczenia na życie dla posiadaczy kart kredytowych w PKO Banku Polskim
  - `65a9b413` · completed · 35 chunków · `ubezpieczenie-na-zycie-do-kart--ogolne-warunki-ubezpieczenia` · Ogólne Warunki Ubezpieczenia na życie
- **W taryfie:** Produkt ubezpieczenia na życie powiązany z kartą kredytową.

### `ubezpieczenie_splaty_hipoteki` — Ubezpieczenie spłaty kredytu hipotecznego

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ubezpieczenie hipoteki, ubezpieczenie kredytu hipotecznego
- **Dokumenty (indeks):**
  - `dd4d8510` · completed · 15 chunków · `ubezpieczenie-kredytu-hipotecz--dokument-zawierajacy-informa` · Dokument Zawierający Informacje o Produkcie Ubezpieczeniowym oraz Informacja dot. przetwarzania dany
  - `d59f2220` · completed · 39 chunków · `ubezpieczenie-kredytu-hipotecz--ogolne-warunki-ubezpieczenia` · Ogólne Warunki Ubezpieczenia Spłaty Kredytu Hipotecznego Pożyczki Hipotecznej na wypadek Utraty Źród
- **W taryfie:** OWU ubezpieczenia spłaty kredytu hipotecznego.

### `moje_podroze24` — Moje Podróże24

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ubezpieczenie turystyczne, podróże24
- **Dokumenty (indeks):**
  - `711fdc53` · completed · 71 chunków · `ubezpieczenie-turystyczne--dokumentem-zawierajacym-informacj` · Dokumentem zawierającym informacje o produkcie ubezpieczeniowym
  - `4fb09306` · queued · 0 chunków · `ubezpieczenie-turystyczne--ogolne-warunki-ubezpieczenia-moje` · Ogólne Warunki Ubezpieczenia Moje Podróże24
- **W taryfie:** Ubezpieczenie turystyczne Moje Podróże24.
- **Kolizje:** Część dokumentów `queued`.

### `bezpieczny_plan` — Bezpieczny Plan

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** bezpieczny plan
- **Dokumenty (indeks):**
  - `57e6f895` · completed · 22 chunków · `bezpieczny-plan--karta-produktu.pdf` · Karta Produktu
  - `26cb41fe` · completed · 35 chunków · `bezpieczny-plan--ogolne-warunki-ubezpieczenia.pdf` · Ogólne Warunki Ubezpieczenia
- **W taryfie:** Karta produktu i OWU Bezpieczny Plan.

### `ochrona_dla_ciebie` — Ochrona dla Ciebie (ubezpieczenie pożyczki)

- **Typ:** ubezpieczenie
- **Aliasy potoczne:** ochrona dla ciebie, ubezpieczenie pożyczki
- **Dokumenty (indeks):**
  - `eef244a5` · completed · 31 chunków · `ubezpieczenie-pozyczki-gotowko--karta-produktu-ubezpieczenia` · Karta Produktu Ubezpieczenia Ochrona dla Ciebie oraz informacja dot. przetwarzania danych osobowych
  - `5e1e3f47` · completed · 43 chunków · `ubezpieczenie-pozyczki-gotowko--warunki-ubezpieczenia-ochron` · Warunki Ubezpieczenia Ochrona dla Ciebie_
- **W taryfie:** Ubezpieczenie pożyczki gotówkowej Ochrona dla Ciebie.

### `bankowosc_elektroniczna` — Bankowość elektroniczna (kanał)

- **Typ:** kanał
- **Aliasy potoczne:** aplikacja mobilna, serwis internetowy, bankowość internetowa, ibl, logowanie
- **Dokumenty (indeks):**
  - `e12c045e` · completed · 91 chunków · `bankowosc-elektroniczna--przewodnik-aplikacja-mobilna.pdf` · Przewodnik - aplikacja mobilna
  - `0feea839` · completed · 118 chunków · `bankowosc-elektroniczna--przewodnik-serwis-internetowy.pdf` · Przewodnik - serwis internetowy
  - `b882e38e` · completed · 75 chunków · `bankowosc-elektroniczna--szczegolowe-warunki-swiadczenia-usl` · Szczegółowe warunki świadczenia usługi bankowości elektronicznej i usługi bankowości telefonicznej o
- **W taryfie:** Instrukcje i warunki usługi BE/tele — nie zawiera taryfy opłat ROR.
- **Kolizje:** Pytania o „przelew w aplikacji” wymagają jednocześnie produktu ROR (TOiP) i ewentualnie przewodnika BE.


## Mapowanie wypowiedzi → produkt (retrieval / safe_query)


Bot powinien **najpierw** ustalić `product_id` (slot lub pamięć sesji po „moje konto to …”), **potem** budować zapytanie do Raggera.

| Sygnał w wypowiedzi | `product_id` | Zapytanie do `/v1/search` (przykład) | Uwagi |
|---------------------|--------------|--------------------------------------|-------|
| „konto dla młodych”, „młodych”, „studenckie” | `pko_konto_dla_mlodych` | `TOiP tabela 5 PKO Konto dla Młodych opłata przelew krajowy` | Nie używać samego „przelew krajowy” |
| „za zero”, „konto zero” | `pko_konto_za_zero` | `PKO Konto za Zero prowadzenie przelew krajowy` | Preferuj doc `adebaa01` / tabela 1 |
| „inteligo” | `konto_inteligo` | `taryfa Inteligo przelew wewnętrzny` | Wybrać cz. I vs II po dacie umowy (jeśli znana) |
| „konto oszczędnościowe”, „oszczędnościowe” (bez nazwy ROR) | `rachunek_oszczednosciowy_plus` | `Rachunek Oszczędnościowy PLUS opłata` | Inne niż „Konto dla Młodych” |
| „euro”, „walutowe”, „zagraniczny przelew walutowy” | `rachunek_walutowy_toip` | `przelew zagraniczny walutowy opłata TOiP` | Nie stosować do przelewu krajowego PLN |
| „junior” (karta/dziecko) | `pko_junior` | `PKO Junior opłaty karta` | Odróżnić od `konto_dziecka` |
| „przelew” + brak produktu | _brak_ → dopytaj | _nie search_ | `fees_question` → `clarify` / wybór konta |
| „ile kosztuje przelew” po ustaleniu konta | z sesji | `opłata przelew krajowy` + nazwa handlowa z tabeli | Rozszerz `safe_query` o `product_name` |

### Stan `safe_query` (SimplyBot, P0)

FAZA 1 (`feat/product-query-scope`): `intent_classifier.local_slots` rozpoznaje lokalnie aliasy
i sygnały z tabeli, wystawiając `Classification.slots["product_id"]`. Dopasowanie
ignoruje wielkość liter i polskie znaki; niejednoznaczne `platinum` oraz wiele
niezależnych produktów nie wybierają produktu. Nazwa konkretnego produktu ma
pierwszeństwo przed wzmianką o kanale i ogólnymi sygnałami z tabeli.

`safe_query(slots, *, product_id=None)` dołącza nazwę z katalogu.
Slot z bieżącej wypowiedzi wygrywa z argumentem `product_id` z sesji. Dla
ustalonego produktu nie używa domyślnego „rachunku oszczędnościowego”. Nieznany
identyfikator nie trafia do query. Snapshot nazw i aliasów jest pakowany w
`bot_core/fixtures/products.json`; test porównuje go z tym dokumentem.
`HttpKnowledgeClient` przekazuje wzbogacone query w dotychczasowym kontrakcie,
bez zgadywania filtrów tytułów ani nieobsługiwanych filtrów dokumentów.

Produkt jest zapamiętywany w rozmowie (opis poniżej). Dla `fees_question` na
trasie wiedzy brak produktu sesji powoduje lokalne dopytanie przed wyszukiwaniem,
z przykładami: PKO Konto za Zero, PKO Konto dla Młodych i Rachunek Oszczędnościowy
PLUS. Bot nie wysyła wtedy zapytania do Raggera i oznacza turę jako wymagającą
doprecyzowania (`clarification_needed=true`). Po podaniu produktu można ponowić
pytanie o opłatę; automatyczne wznowienie poprzedniego pytania nie jest wdrożone.

**Rekomendowany slot:** `account_product` ∈ enum z tego katalogu (`product_id`). Po `product_info` lub wypowiedzi „moje konto to X” — zapis w kontekście tury i wstrzyknięcie nazwy handlowej + `doc_id` hint do zapytania (opcjonalnie `scope.doc_ids` gdy API to wspiera).



## Luki produktowe (demo vs indeks)

- **PKO Konto dla Młodych:** W indeksie jest (`28834b04`, 20 chunków), ale **nazwa produktu nie występuje w title chunków** — tylko slug pliku. *(Retrieval semantyczny bez product_id przegrywa z „przelew” w innych PDF-ach.)*
- **Opłaty przelewu krajowego per ROR:** Wszystkie tabele 02–07 mają **ten sam szablon tytułu** w metadanych. *(Wymagane rozróżnienie po `product_id` lub `doc_id`, nie po tytule.)*
- **Część oprocentowania / Inteligo historycznego:** Wiele PDF-ów w stanie `queued` (0 chunków) w raporcie indeksu. *(Bot nie ma z czego cytować — ingest dokończyć.)*
- **PKO Dom — warunki:** `ubezpieczenie-mieszkania-domu--warunki-…` queued. *(IPA demo o mieszkaniu może abstainować.)*
- **Moje Podróże24 — OWU:** queued. *(—)*
- **Inteligo cz. I–VII (oprocentowanie):** 15–21 często queued. *(Pytania o stare Inteligo bez pokrycia.)*
- **Duplikat Za Zero:** Dwa dokumenty `02-*` w indeksie (`adebaa01`, `3c720a84`). *(Podwójne trafienia / szum w rankingu.)*
- **product_info P1:** Intencja `product_info` nie ma jeszcze mapy do `product_id`. *(„Jakie macie konta dla studentów?” → powinno iść w `pko_konto_dla_mlodych`, nie `unclear`.)*

## `product_id` w rozmowie (bot-core)

Wdrożone w `bot_core/products.py` (dane: `fixtures/products.json`, generowane z tego pliku; test pilnuje spójności z katalogiem):

- Wypowiedź z nazwą lub aliasem produktu („moje konto to konto dla młodych”, „mam konto za zero”) zapisuje `Conversation.product_id` do końca sesji; późniejsza wzmianka go zastępuje, a wypowiedź z dwoma różnymi produktami niczego nie ustawia.
- Sama deklaracja dostaje potwierdzenie („Rozumiem, chodzi o …”) zamiast „Nie zrozumiałem” i nie idzie do Raggera.
- Dla `fees_question` zapytanie dostaje prefiks `TOiP tabela N <nazwa handlowa>`; trafienia z dokumentów produktu (`doc_id` z katalogu) wypierają inne, o ile jakiekolwiek są.
- Pomijane: aliasy zbyt ogólne („auto”, „waluta”, „logowanie”) i produkt typu „kanał” (bankowość elektroniczna).
- `fees_question` bez produktu dopytuje o produkt z trzema przykładami katalogowymi, bez wyszukiwania. Wcześniejsze dopytanie o wiele intencji oraz pozostałe trasy zachowują pierwszeństwo.
- Nadal otwarte: `product_info` bez mapy do produktu; filtr `scope.doc_ids` po stronie Raggera.

## TODO — CORE / RAG


1. ~~**Sesja:**~~ *(zrobione, patrz wyżej)* po wypowiedzi „moje konto to …” / wybór z UI zapisać `product_id` w stanie rozmowy (TTL do końca sesji).
2. **`safe_query`:** dla `fees_question` i `product_info` dołączać `PRODUCT_TITLES[product_id]` zamiast domyślnego oszczędnościowego; brak produktu → `clarify`, nie search.
3. **Ragger (opcjonalnie):** metadane chunka: `product_ids[]`, `toip_table` (np. `5`) — ingest z manifestu.
4. **Eval:** golden pytanie „ile kosztuje przelew krajowy w koncie dla młodych” wymaga top-1 `doc_id` prefiks `28834b04`.
5. **Link krzyżowy:** utrzymywać ten plik przy zmianach korpusu (`ragger-admin corpus grant`, nowe PDF).


## Załącznik: dokumenty indeksu bez mapowania produktu

Pozostałe slugi w indeksie (56): głównie tabele oprocentowania, sekcje TOiP ogólne, pakiety ubezpieczeń kartowych, OWU wtórne.

- `01-komunikat-pko-banku-polskiego-zawiera-m-in-wartosci-oprocentowania-prz` → `6886e5d7` (completed)
- `01-postanowienia-ogolne` → `f18b14cf` (completed)
- `02-zasady-i-terminy-kapitalizacji-odsetek-na-rachunkach-i-kredytach-w-pln` → `162b95cf` (completed)
- `03-cz-i-rachunki-w-ofercie-dla-osob-fizycznych-umowy-zawarte-od-27-czerwc` → `6803d7e6` (queued)
- `04-cz-ii-rachunki-wycofane-z-oferty-dla-osob-fizycznych-umowy-zawarte-do` → `bf0b683c` (queued)
- `05-cz-iii-rachunki-wycofane-z-oferty-dla-osob-fizycznych` → `f40e9384` (queued)
- `06-cz-iv-oszczednosciowe-ksiazeczki-mieszkaniowe-wycofane-z-oferty` → `454d00b9` (queued)
- `07-tabela-nr-3-oprocentowanie-pozyczek-i-kredytow-konsumpcyjnych-oraz-kar` → `3bf13734` (queued)
- `08-cz-i-kredyty-i-pozyczki-konsumpcyjne-wycofane-z-oferty` → `d336c316` (queued)
- `09-cz-ii-karty-kredytowe-wycofane-z-oferty` → `7698ecf0` (queued)
- `10-cz-i-kredyty-na-finansowanie-nieruchomosci-kredyty-hipoteczne-kredyty` → `f6d8c783` (queued)
- `11-tabela-nr-6-oprocentowanie-wycofanych-z-oferty-niekomercyjnych-kredyto` → `816a12e4` (queued)
- `12-dzial-vi-rachunki-szkolnej-kasy-oszczednosci` → `b7bc173d` (completed)
- `12-tabela-nr-7-wartosc-parametrow-zmiennosci` → `c655a413` (queued)
- `13-tabela-nr-9-oprocentowanie-kredytow-na-zakup-papierow-wartosciowych` → `8cdf4988` (queued)
- `14-tabela-nr-10-oprocentowanie-zadluzenia-przeterminowanego` → `a4fbb3dc` (queued)
- `15-czesc-i-konto-inteligo-dla-klientow-ktorzy-zawarli-umowe-rachunku-bank` → `95a34fea` (queued)
- `16-czesc-ii-konto-inteligo-dla-klientow-ktorzy-zawarli-umowe-rachunku-ban` → `cb97c16f` (queued)
- `17-czesc-iii-inteligo-konto-dziecka` → `7c9bf50a` (queued)
- `18-czesc-iv-rachunek-oszczednosciowy-w-ramach-kont-inteligo` → `c2fc1af7` (queued)
- `18-dzial-iv-ror-depozyt-oferowany-do-dnia-31-lipca-2015-r-przez-skok-weso` → `0ecd5051` (completed)
- `19-czesc-v-produkty-kredytowe-w-ramach-kont-inteligo` → `341a94cb` (queued)
- `19-dzial-v-rachunek-lokacyjny-ike-oferowany-do-dnia-31-grudnia-2015-r` → `148bb0a8` (completed)
- `20-czesc-vi-lokaty-w-ramach-kont-inteligo-wycofane-z-oferty` → `43f6cb2d` (completed)
- `20-dzial-vi-oszczednosciowe-ksiazeczki-mieszkaniowe` → `1d57d3ab` (completed)
- … i 31 kolejnych (pełna lista: `.local/indexed-corpus-questions.md`).

---
*Wygenerowano: 2026-12-01 · indeks `ragger-local` · 33 produktów katalogowych.*

