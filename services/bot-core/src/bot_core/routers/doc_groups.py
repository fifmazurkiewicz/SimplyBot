"""D-125: grupy dokumentów użytkowników (lista, tworzenie, członkowie, usuwanie, domyślna)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from bot_core.accounts.deps import get_account_store, get_current_account, require_admin
from bot_core.accounts.store import Account, AccountStore
from bot_core.doc_groups import DEFAULT_GROUP, DocGroup, DocGroupError, DocGroupStore
from bot_core.group_documents import GroupDocumentsClient, GroupDocumentsError

router = APIRouter(tags=["doc-groups"])


def get_doc_groups(request: Request) -> DocGroupStore:
    store: DocGroupStore = request.app.state.doc_groups
    return store


def _documents(request: Request) -> GroupDocumentsClient:
    client: GroupDocumentsClient = request.app.state.group_documents
    return client


Current = Annotated[Account, Depends(get_current_account)]
Groups = Annotated[DocGroupStore, Depends(get_doc_groups)]


def _fail(exc: DocGroupError | GroupDocumentsError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.code)


def _payload(group: DocGroup) -> dict[str, Any]:
    return {
        "group_id": group.group_id,
        "name": group.name,
        "access": group.access,
        "is_default": group.group_id == DEFAULT_GROUP,
    }


def _members_payload(groups: DocGroupStore, group_id: str) -> list[dict[str, str]]:
    return [
        {"account_id": m.account_id, "login": m.login, "role": m.role}
        for m in groups.members(group_id)
    ]


def _manageable(groups: DocGroupStore, account: Account, group_id: str) -> None:
    """Brak dostępu i brak grupy → ten sam 404; członek bez prawa zarządzania → 403."""
    access = groups.access(account, group_id)
    if access is None or (access == "default" and group_id != DEFAULT_GROUP):
        raise HTTPException(status_code=404, detail="group_not_found")
    if access not in ("admin", "owner"):
        raise HTTPException(status_code=403, detail="forbidden")


@router.get("/v1/me/groups")
def my_groups(account: Current, groups: Groups) -> dict[str, Any]:
    return {
        "groups": [_payload(g) for g in groups.list_for(account)],
        "default_group": groups.default_for(account),
    }


class DefaultGroupBody(BaseModel):
    group_id: str = Field(min_length=1, max_length=80)


@router.put("/v1/me/groups/default", status_code=status.HTTP_204_NO_CONTENT)
def set_default_group(body: DefaultGroupBody, account: Current, groups: Groups) -> Response:
    try:
        groups.set_default(account, body.group_id)
    except DocGroupError as exc:
        raise _fail(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.post("/v1/groups", status_code=status.HTTP_201_CREATED)
async def create_group(
    body: GroupCreate, request: Request, account: Current, groups: Groups
) -> dict[str, Any]:
    try:
        slug = groups.check_create(account, body.name)
        await _documents(request).create_group(slug=slug, name=body.name.strip())
        group = groups.create(account, body.name, group_id=slug)
    except (DocGroupError, GroupDocumentsError) as exc:
        raise _fail(exc) from exc
    return _payload(group)


@router.get("/v1/groups/{group_id}/members")
def list_members(group_id: str, account: Current, groups: Groups) -> dict[str, Any]:
    _manageable(groups, account, group_id)
    return {"members": _members_payload(groups, group_id)}


class MemberAdd(BaseModel):
    login: str = Field(min_length=1, max_length=64)


@router.post("/v1/groups/{group_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    group_id: str,
    body: MemberAdd,
    account: Current,
    groups: Groups,
    accounts: Annotated[AccountStore, Depends(get_account_store)],
) -> dict[str, Any]:
    _manageable(groups, account, group_id)
    target = accounts.get_by_login(body.login)
    if target is None:
        raise HTTPException(status_code=404, detail="account_not_found")
    try:
        groups.add_member(group_id, target.id)
    except DocGroupError as exc:
        raise _fail(exc) from exc
    return {"members": _members_payload(groups, group_id)}


@router.delete("/v1/groups/{group_id}/members/{account_id}", status_code=204)
def remove_member(group_id: str, account_id: str, account: Current, groups: Groups) -> Response:
    _manageable(groups, account, group_id)
    try:
        removed = groups.remove_member(group_id, account_id)
    except DocGroupError as exc:
        raise _fail(exc) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="member_not_found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/v1/admin/groups")
def admin_groups(
    _admin: Annotated[Account, Depends(require_admin)], groups: Groups
) -> dict[str, Any]:
    return {
        "groups": [
            {**_payload(g), "members": _members_payload(groups, g.group_id)}
            for g, _ in groups.all_with_members()
        ]
    }


@router.delete("/v1/admin/groups/{group_id}", status_code=204)
async def delete_group(
    group_id: str,
    request: Request,
    _admin: Annotated[Account, Depends(require_admin)],
    groups: Groups,
    confirm: str = "",
) -> Response:
    """Kaskada w Raggerze (dokumenty i chunki) → rejestr lokalny; wymaga ``confirm=<group_id>``."""
    if group_id == DEFAULT_GROUP:
        raise HTTPException(status_code=409, detail="default_group_protected")
    if groups.access(_admin, group_id) is None:
        raise HTTPException(status_code=404, detail="group_not_found")
    if confirm != group_id:
        raise HTTPException(status_code=422, detail="confirmation_required")
    try:
        await _documents(request).delete_group(group_id)
        groups.delete(group_id)
    except (DocGroupError, GroupDocumentsError) as exc:
        raise _fail(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
