# Research

## Fakty początkowe

- `_answer_from_knowledge` zapisuje raw response i surowe top hits przed
  lokalnymi filtrami, potem stosuje `prefer_detail_hits`, a następnie
  `prefer_product_hits`.
- `prefer_product_hits` obecnie zachowuje wyłącznie dowolne trafienia dokumentu
  produktu, nawet gdy nie zawierają dowodu pytanej czynności.
- `knowledge budget exceeded` jest miękką metryką i nie zmienia statusu wyniku.
- `HttpKnowledgeClient.search` zwraca `unavailable` przed HTTP dla pustego lub
  zbyt długiego query, pustych grup oraz `top_k` poza 1..30.

## Hipotezy do rozstrzygnięcia

1. Filtr produktu usuwa ogólny TOiP z dowodem przelewu zagranicznego.
2. Rewrite/query hint nie jest pierwotną przyczyną, ale musi pozostać pokryty.
3. Filtr szczegółu poprawnie rozpoznaje „zagraniczny” albo wymaga korekty.
4. Ragger nie abstainuje i ACL dopuszcza ogólny dokument.
5. Answerer otrzymuje niewłaściwe fragmenty dopiero po filtrach.
6. BLIK z macierzy TOiPA może być odrzucany lokalnie przed HTTP.

## Rozstrzygnięcie

- Live Ragger przez UI `:5175`, query `Opłata za przelew zagraniczny PKO Konto
  za Zero`: HTTP 200, `query_class=retrieve`, `abstain=false`. Top 3 zawierał
  `38-czesc-vii-przelewy-zagraniczne-walutowe` z tabelą 25/50 zł.
- Przyczyna 1: produktowy fragment-odnośnik „zgodnie z Częścią VII” spełniał
  dotychczasowe wzorce słowne, a `prefer_product_hits` usuwał ogólny TOiP.
- Przyczyna 2: `_DETAIL_EVIDENCE["abroad"]` rozpoznawał „za granicą”, ale nie
  przymiotnik „zagraniczny”.
- Query rewrite live nie był użyty przez Ragger (`llm_used=false`); normalizacja
  `Zero` → `0` nie przeszkodziła w retrievalu.
- ACL/abstain/Drex nie wycięły ogólnego dokumentu; Drex zaakceptował go z
  wysokim `p_yes`.
- BLIK z produkcyjnymi granicami (`query`, `groups=["simplybot"]`, `top_k=10`)
  dochodzi do HTTP w teście kontraktowym. Smoke bot-core z syntetycznym kluczem
  zwrócił `provider_response`, nie `invalid_request`; czas 2–3 ms sam nie dowodzi
  lokalnej walidacji.
