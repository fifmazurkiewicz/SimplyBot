"""F1: admin dokumenty grupy simplybot — fake + proxy HTTP do Raggera."""

from __future__ import annotations

from pathlib import Path

import httpx
from bot_core.group_documents import GROUP_ID, HttpGroupDocuments
from bot_core.main import create_app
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
    assert empty.json() == {"group_id": GROUP_ID, "documents": []}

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


def test_http_proxy_posts_group_id_simplybot_to_ragger(tmp_path: Path) -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["method"] = request.method
        body = request.read()
        seen["body"] = body
        assert b'name="group_id"' in body
        assert b"simplybot" in body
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
        group_documents_client=HttpGroupDocuments(http, timeout_s=2.0),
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
