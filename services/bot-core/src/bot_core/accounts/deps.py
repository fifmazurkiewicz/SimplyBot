"""Zależności FastAPI: sesja, CSRF, role."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request, Response, status

from bot_core.accounts.rate_limit import LoginRateLimiter
from bot_core.accounts.store import Account, AccountStore, SessionInfo
from bot_core.config import Settings

COOKIE_SESSION = "sb_session"
COOKIE_CSRF = "sb_csrf"
CSRF_HEADER = "X-CSRF-Token"
Role = Literal["admin", "user"]


def get_account_store(request: Request) -> AccountStore:
    store: AccountStore = request.app.state.accounts
    return store


def get_rate_limiter(request: Request) -> LoginRateLimiter:
    limiter: LoginRateLimiter = request.app.state.login_limiter
    return limiter


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def set_session_cookies(
    response: Response,
    *,
    raw_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    response.set_cookie(
        COOKIE_SESSION,
        raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    response.set_cookie(
        COOKIE_CSRF,
        csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(COOKIE_SESSION, path="/")
    response.delete_cookie(COOKIE_CSRF, path="/")
    # Secure flag nie wpływa na delete w Starlette przy path=/
    _ = settings


def _client_ip(request: Request) -> str:
    # The ASGI server resolves explicitly trusted proxies into request.client.
    # A raw forwarded header is controlled by the caller.
    if request.client:
        return request.client.host
    return "unknown"


def client_ip(request: Request) -> str:
    return _client_ip(request)


def require_csrf(request: Request, session: SessionInfo) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    header = request.headers.get(CSRF_HEADER)
    if not header or header != session.csrf_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "csrf_failed"}},
        )


def resolve_session(
    request: Request,
    store: AccountStore,
    settings: Settings,
    *,
    touch: bool = True,
) -> tuple[Account, SessionInfo, str] | None:
    raw = request.cookies.get(COOKIE_SESSION)
    if not raw:
        return None
    session = store.get_session(raw)
    if session is None:
        return None
    idle = (
        settings.session_idle_timeout_min_admin
        if (account := store.get_by_id(session.account_id)) and account.role == "admin"
        else settings.session_idle_timeout_min_user
    )
    if account is None or not store.session_valid(session, idle_minutes=idle):
        store.delete_session(raw)
        return None
    if touch:
        store.touch_session(session.token_hash)
    return account, session, raw


def get_current_account(
    request: Request,
    store: Annotated[AccountStore, Depends(get_account_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Account:
    resolved = resolve_session(request, store, settings)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "unauthenticated"}},
        )
    account, session, _raw = resolved
    require_csrf(request, session)
    if account.must_change_password and request.url.path not in ("/v1/me", "/v1/auth/password"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "password_change_required"}},
        )
    request.state.account = account
    request.state.session = session
    return account


def get_optional_account(
    request: Request,
    store: Annotated[AccountStore, Depends(get_account_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Account | None:
    resolved = resolve_session(request, store, settings)
    if resolved is None:
        return None
    account, session, _raw = resolved
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        require_csrf(request, session)
    return account


def require_admin(account: Annotated[Account, Depends(get_current_account)]) -> Account:
    if account.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "forbidden"}},
        )
    return account
