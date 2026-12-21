"""F1: admin dokumenty grupy simplybot — fake + proxy HTTP do Raggera."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from bot_core.group_documents import GROUP_ID
from bot_core.main import create_app
from bot_core.ragger_client import HttpRaggerClient
from fastapi.testclient import TestClient

from .auth_helpers import (
    ADMIN_LOGIN,
    ADMIN_PASSWORD,
    authed_client,
    login,
    seed_accounts,
    settings,
)

# Minimalny PDF (nagłówek wystarczy do walidacji %PDF).
MINIMAL_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def test_admin_can_upload_and_list_with_fake(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="admin")
    empty = client.get("/v1/admin/group-documents")
    assert empty.status_code == 200
    assert empty.json() == {
        "group_id": GROUP_ID,
        "documents": [],
        "upload": {"formats": ["pdf"], "max_bytes": 25 * 1024 * 1024},
    }

    upload = client.post(
        "/v1/admin/group-documents",
        files={"file": ("regulamin.pdf", MINIMAL_PDF, "application/pdf")},
    )
    assert upload.status_code == 202, upload.text
    body = upload.json()
    assert body["group_id"] == GROUP_ID
    assert len(body["documents"]) == 1
    doc = body["documents"][0]
    assert doc["filename"] == "regulamin.pdf"
    assert doc["status"] == "queued"
    assert doc["job_id"]

    listed = client.get("/v1/admin/group-documents")
    assert listed.status_code == 200
    assert len(listed.json()["documents"]) == 1

    job = client.get(f"/v1/admin/group-documents/jobs/{doc['job_id']}")
    assert job.status_code == 200
    assert job.json()["status"] == "completed"
    assert job.json()["doc_id"] == doc["doc_id"]


def test_user_cannot_upload_group_documents(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user")
    response = client.post(
        "/v1/admin/group-documents",
        files={"file": ("x.pdf", MINIMAL_PDF, "application/pdf")},
    )
    assert response.status_code == 403


def test_reject_non_pdf(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="admin")
    response = client.post(
        "/v1/admin/group-documents",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "not_pdf"


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MINIMAL_DOCX = b"PK\x03\x04" + b"\x00" * 32


def test_docx_rejected_when_flag_off(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="admin")
    response = client.post(
        "/v1/admin/group-documents",
        files={"file": ("umowa.docx", MINIMAL_DOCX, DOCX_MIME)},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "unsupported_type"


def test_docx_accepted_when_flag_on(tmp_path: Path) -> None:
    client = authed_client(
        tmp_path, role="admin", app_settings=settings(tmp_path, group_docs_docx_enabled=True)
    )
    listed = client.get("/v1/admin/group-documents").json()
    assert listed["upload"]["formats"] == ["pdf", "docx"]
    response = client.post(
        "/v1/admin/group-documents",
        files={"file": ("umowa.docx", MINIMAL_DOCX, DOCX_MIME)},
    )
    assert response.status_code == 202, response.text
    assert response.json()["documents"][0]["filename"] == "umowa.docx"


@pytest.mark.parametrize(
    ("name", "content", "mime"),
    [
        ("fake.docx", b"%PDF-1.4 not a zip", DOCX_MIME),  # rozszerzenie kłamie
        ("umowa.docx", MINIMAL_DOCX, "text/plain"),  # zły MIME
        ("umowa.doc", MINIMAL_DOCX, DOCX_MIME),  # stary format
    ],
)
def test_docx_validation_rejects_mismatches(
    tmp_path: Path, name: str, content: bytes, mime: str
) -> None:
    client = authed_client(
        tmp_path, role="admin", app_settings=settings(tmp_path, group_docs_docx_enabled=True)
    )
    response = client.post("/v1/admin/group-documents", files={"file": (name, content, mime)})
    assert response.status_code == 422
    assert response.json()["detail"] == "unsupported_type"


def test_docx_too_large(tmp_path: Path) -> None:
    client = authed_client(
        tmp_path, role="admin", app_settings=settings(tmp_path, group_docs_docx_enabled=True)
    )
    big = MINIMAL_DOCX + b"0" * (25 * 1024 * 1024)
    response = client.post(
        "/v1/admin/group-documents", files={"file": ("big.docx", big, DOCX_MIME)}
    )
    assert response.status_code == 413


def test_http_proxy_forwards_docx_with_docx_mime(tmp_path: Path) -> None:
    seen: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return _detail(200, ["simplybot"])
        seen["body"] = request.read()
        return httpx.Response(
            202,
            json={
                "items": [
                    {
                        "filename": "umowa.docx",
                        "status": "queued",
                        "doc_id": "22222222-2222-2222-2222-222222222222",
                        "job_id": "33333333-3333-3333-3333-333333333333",
                    }
                ]
            },
        )

    http = httpx.AsyncClient(base_url="https://ragger.test", transport=httpx.MockTransport(handler))
    app = create_app(
        settings(tmp_path, group_docs_docx_enabled=True),
        group_documents_client=HttpRaggerClient(http, timeout_s=2.0),
    )
    seed_accounts(app)
    with TestClient(app) as client:
        login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
        response = client.post(
            "/v1/admin/group-documents",
            files={"file": ("umowa.docx", MINIMAL_DOCX, DOCX_MIME)},
        )
    assert response.status_code == 202, response.text
    assert DOCX_MIME.encode() in seen["body"]


def test_http_proxy_posts_target_group_simplybot_to_ragger(tmp_path: Path) -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":  # weryfikacja grupy po uploadzie
            return _detail(200, ["simplybot"])
        seen["path"] = request.url.path
        seen["method"] = request.method
        body = request.read()
        seen["body"] = body
        assert b'name="target"\r\n\r\ngroup:simplybot' in body
        assert b'name="group_id"' not in body  # Ragger: target i group_id naraz → 422
        assert b'name="files[]"' in body
        return httpx.Response(
            202,
            json={
                "batch_id": "11111111-1111-1111-1111-111111111111",
                "items": [
                    {
                        "filename": "toip.pdf",
                        "status": "queued",
                        "doc_id": "22222222-2222-2222-2222-222222222222",
                        "job_id": "33333333-3333-3333-3333-333333333333",
                        "version": 1,
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(base_url="https://ragger.test", transport=transport)
    app = create_app(
        settings(tmp_path),
        group_documents_client=HttpRaggerClient(http, timeout_s=2.0),
    )
    seed_accounts(app)
    client = TestClient(app)
    login(client, ADMIN_LOGIN, ADMIN_PASSWORD)

    response = client.post(
        "/v1/admin/group-documents",
        files={"file": ("toip.pdf", MINIMAL_PDF, "application/pdf")},
    )
    assert response.status_code == 202, response.text
    assert seen["path"] == "/v1/documents"
    assert seen["method"] == "POST"
    docs = response.json()["documents"]
    assert docs[0]["doc_id"] == "22222222-2222-2222-2222-222222222222"
    assert docs[0]["job_id"] == "33333333-3333-3333-3333-333333333333"


def test_unauthenticated_gets_401(tmp_path: Path) -> None:
    app = create_app(settings(tmp_path))
    client = TestClient(app)
    response = client.get("/v1/admin/group-documents")
    assert response.status_code == 401


# --- F1 #181: klucz write, target i weryfikacja grupy po uploadzie -----------------

DOC_ID = "22222222-2222-2222-2222-222222222222"
READ_KEY = "F1synth-read-" + "a" * 8
WRITE_KEY = "F1synth-write-" + "b" * 8


def _queued(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        202,
        json={
            "batch_id": "11111111-1111-1111-1111-111111111111",
            "items": [
                {
                    "filename": "toip.pdf",
                    "status": "queued",
                    "doc_id": DOC_ID,
                    "job_id": "33333333-3333-3333-3333-333333333333",
                    "version": 1,
                }
            ],
        },
    )


def _detail(status: int, groups: list[str] | None = None) -> httpx.Response:
    if status != 200:
        return httpx.Response(status)
    return httpx.Response(200, json={"document": {"doc_id": DOC_ID, "group_ids": groups}})


def _ragger_app(
    tmp_path: Path, upload: Callable[[httpx.Request], httpx.Response], detail: httpx.Response
) -> tuple[TestClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "POST":
            return upload(request)
        return detail

    app = create_app(
        settings(
            tmp_path,
            knowledge_client="http",
            ragger_base_url="https://ragger.test",
            ragger_api_key=READ_KEY,
            ragger_upload_api_key=WRITE_KEY,
        )
    )
    transport = httpx.MockTransport(handler)
    documents = app.state.group_documents
    documents._http._transport = transport
    documents._upload_http._transport = transport
    seed_accounts(app)
    client = TestClient(app)
    login(client, ADMIN_LOGIN, ADMIN_PASSWORD)
    return client, seen


def _post(client: TestClient) -> httpx.Response:
    response: httpx.Response = client.post(
        "/v1/admin/group-documents",
        files={"file": ("toip.pdf", MINIMAL_PDF, "application/pdf")},
    )
    return response


def test_upload_uses_write_key_and_verifies_with_read_key(tmp_path: Path) -> None:
    client, seen = _ragger_app(tmp_path, _queued, _detail(200, ["simplybot"]))

    response = _post(client)

    assert response.status_code == 202, response.text
    upload, verify = seen
    assert upload.headers["authorization"] == f"Bearer {WRITE_KEY}"
    assert verify.url.path == f"/v1/documents/{DOC_ID}"
    assert verify.headers["authorization"] == f"Bearer {READ_KEY}"


@pytest.mark.parametrize(
    "detail", [_detail(200, ["pkobp"]), _detail(404)], ids=["other-group", "invisible"]
)
def test_document_outside_simplybot_is_reported(tmp_path: Path, detail: httpx.Response) -> None:
    client, _ = _ragger_app(tmp_path, _queued, detail)

    response = _post(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "wrong_group"


def test_unverifiable_group_does_not_block_upload(tmp_path: Path) -> None:
    client, _ = _ragger_app(tmp_path, _queued, _detail(500))

    assert _post(client).status_code == 202


@pytest.mark.parametrize("code", ["insufficient_scope", "target_forbidden"])
def test_ragger_403_maps_to_forbidden_without_retry(tmp_path: Path, code: str) -> None:
    client, seen = _ragger_app(
        tmp_path, lambda _r: httpx.Response(403, json={"error": code}), _detail(200, [])
    )

    response = _post(client)

    assert response.status_code == 403
    assert response.json()["detail"] == "forbidden"
    assert len(seen) == 1


def test_ragger_timeout_is_unavailable_without_retry(tmp_path: Path) -> None:
    def slow(_r: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    client, seen = _ragger_app(tmp_path, slow, _detail(200, []))

    response = _post(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "ragger_unavailable"
    assert len(seen) == 1


def test_upload_key_falls_back_to_read_key(tmp_path: Path) -> None:
    app = create_app(
        settings(
            tmp_path,
            knowledge_client="http",
            ragger_base_url="https://ragger.test",
            ragger_api_key=READ_KEY,
        )
    )
    documents = app.state.group_documents
    assert documents._upload_http is documents._http
