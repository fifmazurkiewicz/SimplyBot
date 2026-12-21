"""Port i typy dokumentów grupy ``simplybot``; HTTP izoluje ``ragger_client``."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from bot_core.knowledge import humanize_title
from bot_core.turns import KNOWLEDGE_GROUPS

GROUP_ID = KNOWLEDGE_GROUPS[0]
MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_UPLOAD_BYTES = MAX_PDF_BYTES
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GroupDocumentsErrorCode = Literal[
    "not_pdf",
    "unsupported_type",
    "too_large",
    "job_not_found",
    "ragger_unavailable",
    "forbidden",
    "upload_rejected",
    "wrong_group",
    "group_exists",
    "group_limit_exceeded",
    "group_not_found",
]


@dataclass(frozen=True)
class GroupDocumentItem:
    doc_id: str
    filename: str
    title: str
    status: str
    job_id: str | None = None
    version: int | None = None
    created_at: str | None = None
    updated_at: str | None = None


@dataclass(frozen=True)
class GroupDocumentJob:
    job_id: str
    doc_id: str
    status: str
    chunks_count: int = 0
    error_code: str | None = None


class GroupDocumentsError(Exception):
    def __init__(self, code: GroupDocumentsErrorCode, *, status_code: int = 502) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class GroupDocumentsClient(Protocol):
    async def upload(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str | None,
        group_id: str = GROUP_ID,
    ) -> list[GroupDocumentItem]: ...
    async def list_documents(self, group_id: str = GROUP_ID) -> list[GroupDocumentItem]: ...
    async def job_status(self, job_id: str) -> GroupDocumentJob: ...
    async def create_group(self, *, slug: str, name: str) -> None: ...
    async def delete_group(self, group_id: str) -> None: ...


def _base_name(filename: str) -> str:
    return filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip() or "upload.pdf"


def upload_kind(
    filename: str, content: bytes, content_type: str | None, *, allow_docx: bool = True
) -> str:
    """Zwraca ``"pdf"`` lub ``"docx"``; błąd walidacji → :class:`GroupDocumentsError`."""

    ext = _base_name(filename).lower().rsplit(".", 1)[-1]
    mime = (content_type or "").split(";")[0].strip().lower()
    if ext == "pdf":
        if mime and "pdf" not in mime and mime != "application/octet-stream":
            raise GroupDocumentsError("not_pdf", status_code=422)
        if not content.startswith(b"%PDF"):
            raise GroupDocumentsError("not_pdf", status_code=422)
        kind = "pdf"
    elif ext == "docx":
        if not allow_docx:
            raise GroupDocumentsError("unsupported_type", status_code=422)
        if mime and mime not in (DOCX_MIME, "application/octet-stream"):
            raise GroupDocumentsError("unsupported_type", status_code=422)
        if not content.startswith(b"PK\x03\x04"):
            raise GroupDocumentsError("unsupported_type", status_code=422)
        kind = "docx"
    else:
        code: GroupDocumentsErrorCode = "unsupported_type" if allow_docx else "not_pdf"
        raise GroupDocumentsError(code, status_code=422)
    if len(content) > MAX_UPLOAD_BYTES:
        raise GroupDocumentsError("too_large", status_code=413)
    return kind


@dataclass
class FakeGroupDocuments:
    """Lokalny stub bez Raggera — CI i ``knowledge_client=fake``."""

    _items: list[GroupDocumentItem] = field(default_factory=list)
    _jobs: dict[str, GroupDocumentJob] = field(default_factory=dict)
    _doc_group: dict[str, str] = field(default_factory=dict)  # doc_id → group_id
    groups: dict[str, str] = field(default_factory=dict)  # slug → name (grupy utworzone)

    async def create_group(self, *, slug: str, name: str) -> None:
        if slug in self.groups:
            raise GroupDocumentsError("group_exists", status_code=409)
        self.groups[slug] = name

    async def delete_group(self, group_id: str) -> None:
        self.groups.pop(group_id, None)
        gone = {d for d, g in self._doc_group.items() if g == group_id}
        self._items = [i for i in self._items if i.doc_id not in gone]
        for doc_id in gone:
            del self._doc_group[doc_id]

    async def upload(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str | None,
        group_id: str = GROUP_ID,
    ) -> list[GroupDocumentItem]:
        upload_kind(filename, content, content_type)
        name = _base_name(filename)
        doc_id, job_id = uuid.uuid4().hex, uuid.uuid4().hex
        now = datetime.now(UTC).isoformat()
        item = GroupDocumentItem(doc_id, name, humanize_title(name), "queued", job_id, 1, now, now)
        self._items.insert(0, item)
        self._doc_group[doc_id] = group_id
        self._jobs[job_id] = GroupDocumentJob(job_id, doc_id, "queued")
        return [item]

    async def list_documents(self, group_id: str = GROUP_ID) -> list[GroupDocumentItem]:
        return [i for i in self._items if self._doc_group.get(i.doc_id, GROUP_ID) == group_id]

    async def job_status(self, job_id: str) -> GroupDocumentJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise GroupDocumentsError("job_not_found", status_code=404)
        if job.status == "queued":
            done = GroupDocumentJob(job.job_id, job.doc_id, "completed", chunks_count=1)
            self._jobs[job_id] = done
            self._items = [
                GroupDocumentItem(
                    i.doc_id,
                    i.filename,
                    i.title,
                    "completed" if i.job_id == job_id else i.status,
                    i.job_id,
                    i.version,
                    i.created_at,
                    i.updated_at,
                )
                for i in self._items
            ]
            return done
        return job


def _iso(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _map_upload_item(row: Any) -> GroupDocumentItem:
    if not isinstance(row, dict):
        raise GroupDocumentsError("ragger_unavailable", status_code=502)
    filename = str(row.get("filename") or "upload.pdf")
    job_raw, version = row.get("job_id"), row.get("version")
    return GroupDocumentItem(
        str(row.get("doc_id") or ""),
        filename,
        humanize_title(str(row.get("title") or filename)),
        str(row.get("status") or "queued"),
        str(job_raw) if job_raw else None,
        int(version) if isinstance(version, int) else None,
        _iso(row.get("created_at")),
        _iso(row.get("updated_at")),
    )


def _map_list_item(row: Any, group_id: str = GROUP_ID) -> GroupDocumentItem | None:
    if not isinstance(row, dict) or not isinstance((doc := row.get("document")), dict):
        return None
    groups = doc.get("group_ids") or []
    if isinstance(groups, list) and groups and group_id not in groups:
        return None
    filename = str(doc.get("filename") or "document.pdf")
    job_raw, version = row.get("job_id"), row.get("version")
    return GroupDocumentItem(
        str(doc.get("doc_id") or ""),
        filename,
        humanize_title(str(doc.get("title") or filename)),
        str(row.get("ingest_status") or "unknown"),
        str(job_raw) if job_raw else None,
        int(version) if isinstance(version, int) else None,
        _iso(doc.get("created_at")),
        _iso(doc.get("updated_at")),
    )


def item_payload(item: GroupDocumentItem) -> dict[str, Any]:
    body: dict[str, Any] = {
        "doc_id": item.doc_id,
        "filename": item.filename,
        "title": item.title,
        "status": item.status,
        "job_id": item.job_id,
    }
    if item.version is not None:
        body["version"] = item.version
    body["created_at"] = item.created_at
    body["updated_at"] = item.updated_at
    return body


def job_payload(job: GroupDocumentJob) -> dict[str, Any]:
    return {
        "job_id": job.job_id,
        "doc_id": job.doc_id,
        "status": job.status,
        "chunks_count": job.chunks_count,
        "error_code": job.error_code,
    }


def __getattr__(name: str) -> Any:
    if name == "HttpGroupDocuments":
        from bot_core.ragger_client import HttpRaggerClient

        return HttpRaggerClient
    raise AttributeError(name)
