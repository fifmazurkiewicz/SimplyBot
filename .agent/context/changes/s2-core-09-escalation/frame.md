# Frame — s2-core-09-escalation (CORE-09)

**Problem:** Bot nie kończy bezpiecznie rozmowy przy fraudzie, złości i 2× niezrozumieniu ani nie zostawia zgłoszenia dla admina (D-46).

**Outcome:** Eskalacja kończy rozmowę, przerywa aktywny flow bez commit, zapisuje powód + krótkie podsumowanie + transkrypt zredagowany z PII; GET (dev) do odczytu zgłoszeń (CORE-12 bez UI).

**Poza zakresem:** UI admina (CORE-12), protective_lock A-26 (MB-02), zmiany `classifier.py` (codex), Langfuse.

**Zaakceptowane przez koordynatora** (2026-11-29).
