# Implementation review — sh-09-sentry

Druga runda własna tej samej sesji (nie niezależna). Wynik: **APPROVE z uwagami**.

| ID | Ustalenie | Dyspozycja |
|---|---|---|
| REV-01 | Wyjątek utworzony w `_technical_failure` nie był rzucony, więc zdarzenie nie ma ramek stosu; wystarczy dla typu/etapu | Accept: wartość diagnostyczna niska, bez ryzyka PII |
| REV-02 | Dwie kopie `monitoring.py` mogą się rozjechać | Accept: wspólna biblioteka poza zakresem; test PII w obu serwisach |
| REV-03 | UI i OpenRouter bez monitoringu | Deferred: opisane w `docs/monitoring.md` |
| REV-04 | `capture_technical_error` w `turns.py` — równoległe zmiany innych agentów mogą dać konflikt | Accept: dwie linie |
