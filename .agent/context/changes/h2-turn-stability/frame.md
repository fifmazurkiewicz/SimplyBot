# H2 — stabilność tury i logowanie

## Problem

1. Redakcja PII w logach bot-core ustawia `record.args=None` → placeholdery w logach startowych i `TypeError` w uvicorn access log (`--no-access-log` jako obejście).
2. `turn failed` bez przyczyny w lokalnym logu / Debug; UI może pokazać „problem techniczny” bez kodu.
3. Smoke: treść (zwłaszcza kwoty) ma wynikać z finalnej ramki `answer` / `knowledge_answer`, nie z chwilowych tokenów.
4. Brak linku z widoku Rozmowy (admin) do tury w zakładce Debug.

## Sukces

- Redakcja na sformatowanej wiadomości; `args` nie jest `None`; access log działa.
- Każdy `turn failed` / „problem techniczny” ma bezpieczny kod przyczyny (log + Debug + UI).
- Test: finalna `knowledge_answer` rozstrzyga kwoty w treści tury.
- Z detalu Rozmowy admin może otworzyć turę w Debug.

## Poza zakresem

Track B, CORE-17, API-05/MCP. Pełne golden/bench = właściciel. Budżety czasu miękkie.
