"""Klient uploadu PDF do Raggera (F1): `POST /v1/documents` z `target=group:<grupa>`.

Zwraca surowy `httpx.Response` (także 4xx/5xx, w tym 403 `target_forbidden`);
mapowanie na błędy API robi handler. Wyjątki httpx (np. `TimeoutException`)
propagują. Bez retry. Ragger sprzed F1 ignoruje `target` i przypisuje grupy klucza —
dlatego handler i tak weryfikuje grupę dokumentu po uploadzie.
"""

from __future__ import annotations

import httpx

from bot_core.turns import KNOWLEDGE_GROUPS

TARGET_GROUP = KNOWLEDGE_GROUPS[0]  # D-62: ta sama grupa, którą przeszukuje czat
UPLOAD_TIMEOUT_S = 60.0


async def upload_pdf(http: httpx.AsyncClient, filename: str, pdf: bytes) -> httpx.Response:
    return await http.post(
        "/v1/documents",
        files={"files[]": (filename, pdf, "application/pdf")},
        data={"target": f"group:{TARGET_GROUP}"},
        timeout=UPLOAD_TIMEOUT_S,
        follow_redirects=False,
    )
