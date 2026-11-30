"""Endpointy auth: login/logout/me/password + admin create user."""

from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, StringConstraints

from bot_core.accounts import passwords
from bot_core.accounts.deps import (
    clear_session_cookies,
    client_ip,
    get_account_store,
    get_current_account,
    get_rate_limiter,
    get_settings,
    require_admin,
    resolve_session,
    set_session_cookies,
)
from bot_core.accounts.rate_limit import LoginRateLimiter
from bot_core.accounts.store import Account, AccountStore
from bot_core.config import Settings

logger = logging.getLogger("bot_core.accounts")

router = APIRouter(prefix="/v1", tags=["accounts"])

# Stały hash do wyrównania czasu przy nieistniejącym loginie (bez logowania hasła).
_TIMING_HASH = passwords.hash_password("timing-dummy-not-used-as-real-password")

LoginStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
PasswordStr = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class LoginBody(BaseModel):
    login: LoginStr
    password: PasswordStr


class PasswordChangeBody(BaseModel):
    current_password: PasswordStr
    new_password: PasswordStr


class CreateUserBody(BaseModel):
    login: LoginStr
    password: PasswordStr
    role: Literal["admin", "user"] = "user"
    must_change_password: bool = True


class MeOut(BaseModel):
    id: str
    login: str
    role: Literal["admin", "user"]
    must_change_password: bool


def _me(account: Account) -> MeOut:
    return MeOut(
        id=account.id,
        login=account.login,
        role=account.role,
        must_change_password=account.must_change_password,
    )


def _idle_absolute(settings: Settings, role: str) -> tuple[int, int]:
    if role == "admin":
        return settings.session_idle_timeout_min_admin, settings.session_absolute_timeout_h_admin
    return settings.session_idle_timeout_min_user, settings.session_absolute_timeout_h_user


@router.post("/auth/login")
def login(
    body: LoginBody,
    request: Request,
    response: Response,
    store: Annotated[AccountStore, Depends(get_account_store)],
    limiter: Annotated[LoginRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MeOut:
    # Nigdy nie logować body.password / hasła.
    ip = client_ip(request)
    login_key = f"login:{body.login.lower()}"
    ip_key = f"ip:{ip}"
    limiter_ip: LoginRateLimiter = request.app.state.login_limiter_ip

    for key, lim in ((login_key, limiter), (ip_key, limiter_ip)):
        retry = lim.check(key)
        if retry is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={"error": {"code": "login_locked", "retry_after": retry}},
                headers={"Retry-After": str(retry)},
            )

    account = store.get_by_login(body.login)
    password_hash = account.password_hash if account else _TIMING_HASH
    ok = passwords.verify_password(password_hash, body.password) and account is not None

    if not ok:
        limiter.register_failure(login_key)
        limiter_ip.register_failure(ip_key)
        logger.info("login_failed", extra={"login_present": account is not None})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "invalid_credentials"}},
        )

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "invalid_credentials"}},
        )
    if passwords.needs_rehash(account.password_hash):
        store.set_password(account.id, body.password, clear_must_change=False)

    limiter.clear(login_key)
    limiter_ip.clear(ip_key)
    idle, absolute = _idle_absolute(settings, account.role)
    raw, session = store.create_session(account, idle_minutes=idle, absolute_hours=absolute)
    store.touch_login(account.id)
    set_session_cookies(response, raw_token=raw, csrf_token=session.csrf_token, settings=settings)
    logger.info("login_ok", extra={"account_id": account.id, "role": account.role})
    return _me(account)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    store: Annotated[AccountStore, Depends(get_account_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    resolved = resolve_session(request, store, settings)
    if resolved is not None:
        account, session, raw = resolved
        from bot_core.accounts.deps import require_csrf

        require_csrf(request, session)
        store.delete_session(raw)
        logger.info("logout", extra={"account_id": account.id})
    clear_session_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
def me(account: Annotated[Account, Depends(get_current_account)]) -> MeOut:
    # GET: require_csrf pomija — get_current_account woła require_csrf, które dla GET wraca
    return _me(account)


@router.post("/auth/password")
def change_password(
    body: PasswordChangeBody,
    account: Annotated[Account, Depends(get_current_account)],
    store: Annotated[AccountStore, Depends(get_account_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    response: Response,
) -> MeOut:
    if not passwords.verify_password(account.password_hash, body.current_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "invalid_credentials"}},
        )
    try:
        store.set_password(account.id, body.new_password, clear_must_change=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "weak_password", "message": str(exc)}},
        ) from exc
    store.delete_sessions_for_account(account.id)
    refreshed = store.get_by_id(account.id)
    if refreshed is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": {"code": "account_missing"}},
        )
    idle, absolute = _idle_absolute(settings, refreshed.role)
    raw, session = store.create_session(refreshed, idle_minutes=idle, absolute_hours=absolute)
    set_session_cookies(response, raw_token=raw, csrf_token=session.csrf_token, settings=settings)
    logger.info("password_changed", extra={"account_id": account.id})
    return _me(refreshed)


@router.get("/accounts")
def list_users(
    _admin: Annotated[Account, Depends(require_admin)],
    store: Annotated[AccountStore, Depends(get_account_store)],
) -> dict[str, Any]:
    return {
        "accounts": [
            {
                "id": account.id,
                "login": account.login,
                "role": account.role,
                "must_change_password": account.must_change_password,
            }
            for account in store.list_accounts()
        ]
    }


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_user(
    body: CreateUserBody,
    _admin: Annotated[Account, Depends(require_admin)],
    store: Annotated[AccountStore, Depends(get_account_store)],
) -> dict[str, Any]:
    try:
        created = store.create_account(
            body.login,
            body.password,
            body.role,
            must_change_password=body.must_change_password,
        )
    except ValueError as exc:
        code = "login_taken" if "zajęty" in str(exc) else "weak_password"
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": code, "message": str(exc)}},
        ) from exc
    logger.info(
        "account_created",
        extra={"account_id": created.id, "role": created.role, "by": _admin.id},
    )
    return {
        "id": created.id,
        "login": created.login,
        "role": created.role,
        "must_change_password": created.must_change_password,
    }
