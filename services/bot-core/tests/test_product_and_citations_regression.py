"""Regresje z rozmowy właściciela: redakcja URL-i i id, linie źródeł, dokumenty ogólne."""

from bot_core.debug_trace import mask_secrets
from bot_core.escalation.service import join_reply
from bot_core.persona.masking import redact_pii
from bot_core.prompts import ANSWER_RULES

URL = "https://www.pkobp.pl/api/public/5ca7cf34-8582-40c3-9d65-1e3c279933d2.pdf"
# Cyfry wyglądające jak telefon (UUID) i jak PESEL (request_id).
DOC_ID = "f1af967d-4ae5-4012-8455-057f0e2926b0"
REQUEST_ID = "12345678901e484c82105bea8c478fd0"


def test_debug_view_keeps_urls_and_technical_ids() -> None:
    trace = {"url": URL, "doc_id": DOC_ID, "request_id": REQUEST_ID}
    assert mask_secrets(trace) == trace


def test_personal_numbers_next_to_ids_are_still_redacted() -> None:
    text = f"{DOC_ID} PESEL 44051401359 tel. 600 700 800 konto 12345678901234567890123456"
    result = redact_pii(text)
    assert DOC_ID in result
    for leaked in ("44051401359", "600 700 800", "12345678901234567890123456"):
        assert leaked not in result


def test_each_source_is_on_its_own_line() -> None:
    reply = ["Opłata wynosi 5 zł.", "Źródło: Taryfa, s. 1.", "Źródło: Regulamin."]
    assert join_reply(reply) == "Opłata wynosi 5 zł.\nŹródło: Taryfa, s. 1.\nŹródło: Regulamin."


def test_rules_allow_shared_documents_and_reject_only_other_products() -> None:
    assert "z dokumentów ogólnych, wspólnych dla wielu produktów" in ANSWER_RULES
    assert "Odrzucaj tylko dokumenty wyraźnie dotyczące innego produktu" in ANSWER_RULES
