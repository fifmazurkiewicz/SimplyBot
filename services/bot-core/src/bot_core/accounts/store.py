"""CRUD kont i sesji serwerowych (hash tokenu w SQLite)."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from bot_core.accounts import db, passwords

Role = Literal["admin", "user"]


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Account:
    id: str
    login: str
    role: Role
    must_change_password: bool
    password_hash: str = ""


@dataclass(frozen=True)
class SessionInfo:
    token_hash: str
    account_id: str
    csrf_token: str
    created_at: datetime
    last_seen_at: datetime
    absolute_expires_at: datetime


class AccountStore:
    def __init__(self, database_path: str) -> None:
        self._path = database_path
        db.init_database(database_path)

    def count(self) -> int:
        with db.connection(self._path) as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM accounts").fetchone()
            return int(row["n"]) if row else 0

    def get_by_id(self, account_id: str) -> Account | None:
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT id, login, role, must_change_password, password_hash "
                "FROM accounts WHERE id = ?",
                (account_id,),
            ).fetchone()
        return self._account(row) if row else None

    def get_by_login(self, login: str) -> Account | None:
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT id, login, role, must_change_password, password_hash "
                "FROM accounts WHERE login = ? COLLATE NOCASE",
                (login.strip(),),
            ).fetchone()
        return self._account(row) if row else None

    def list_accounts(self) -> list[Account]:
        with db.connection(self._path) as conn:
            rows = conn.execute(
                "SELECT id, login, role, must_change_password, password_hash "
                "FROM accounts ORDER BY login COLLATE NOCASE"
            ).fetchall()
        return [self._account(row) for row in rows]

    def create_account(
        self,
        login: str,
        password: str,
        role: Role,
        *,
        must_change_password: bool = False,
        password_hash: str | None = None,
        skip_password_policy: bool = False,
    ) -> Account:
        login = login.strip()
        if not login or len(login) > 64:
            raise ValueError("nieprawidłowy login")
        if self.get_by_login(login) is not None:
            raise ValueError("login zajęty")
        if password_hash is None:
            if not skip_password_policy:
                policy = passwords.validate_password_policy(password)
                if policy:
                    raise ValueError(policy)
            if not password:
                raise ValueError("hasło wymagane")
            password_hash = passwords.hash_password(password)
        account_id = uuid.uuid4().hex
        now = _iso(_utcnow())
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT INTO accounts "
                "(id, login, password_hash, role, must_change_password, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, login, password_hash, role, int(must_change_password), now),
            )
        return Account(
            id=account_id,
            login=login,
            role=role,
            must_change_password=must_change_password,
            password_hash=password_hash,
        )

    def set_password(self, account_id: str, new_password: str, *, clear_must_change: bool) -> None:
        policy = passwords.validate_password_policy(new_password)
        if policy:
            raise ValueError(policy)
        password_hash = passwords.hash_password(new_password)
        with db.connection(self._path) as conn:
            conn.execute(
                "UPDATE accounts SET password_hash = ?, "
                "must_change_password = CASE WHEN ? THEN 0 ELSE must_change_password END "
                "WHERE id = ?",
                (password_hash, clear_must_change, account_id),
            )

    def touch_login(self, account_id: str) -> None:
        with db.connection(self._path) as conn:
            conn.execute(
                "UPDATE accounts SET last_login_at = ? WHERE id = ?",
                (_iso(_utcnow()), account_id),
            )

    def create_session(
        self,
        account: Account,
        *,
        idle_minutes: int,
        absolute_hours: int,
    ) -> tuple[str, SessionInfo]:
        raw = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        now = _utcnow()
        info = SessionInfo(
            token_hash=hash_session_token(raw),
            account_id=account.id,
            csrf_token=csrf,
            created_at=now,
            last_seen_at=now,
            absolute_expires_at=now + timedelta(hours=absolute_hours),
        )
        # idle_minutes używane przy walidacji, nie przy insert
        _ = idle_minutes
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT INTO sessions "
                "(token_hash, account_id, csrf_token, created_at, "
                "last_seen_at, absolute_expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    info.token_hash,
                    info.account_id,
                    info.csrf_token,
                    _iso(info.created_at),
                    _iso(info.last_seen_at),
                    _iso(info.absolute_expires_at),
                ),
            )
        return raw, info

    def get_session(self, raw_token: str) -> SessionInfo | None:
        token_hash = hash_session_token(raw_token)
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT token_hash, account_id, csrf_token, created_at, last_seen_at, "
                "absolute_expires_at FROM sessions WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
        if row is None:
            return None
        return SessionInfo(
            token_hash=row["token_hash"],
            account_id=row["account_id"],
            csrf_token=row["csrf_token"],
            created_at=_parse(row["created_at"]),
            last_seen_at=_parse(row["last_seen_at"]),
            absolute_expires_at=_parse(row["absolute_expires_at"]),
        )

    def touch_session(self, token_hash: str) -> None:
        with db.connection(self._path) as conn:
            conn.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
                (_iso(_utcnow()), token_hash),
            )

    def delete_session(self, raw_token: str) -> None:
        with db.connection(self._path) as conn:
            conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (hash_session_token(raw_token),),
            )

    def delete_sessions_for_account(self, account_id: str) -> None:
        with db.connection(self._path) as conn:
            conn.execute("DELETE FROM sessions WHERE account_id = ?", (account_id,))

    def session_valid(
        self,
        session: SessionInfo,
        *,
        idle_minutes: int,
        now: datetime | None = None,
    ) -> bool:
        now = now or _utcnow()
        if now >= session.absolute_expires_at:
            return False
        idle_deadline = session.last_seen_at + timedelta(minutes=idle_minutes)
        return now < idle_deadline

    @staticmethod
    def _account(row: sqlite3.Row) -> Account:
        role: Role = row["role"]
        return Account(
            id=str(row["id"]),
            login=str(row["login"]),
            role=role,
            must_change_password=bool(row["must_change_password"]),
            password_hash=str(row["password_hash"]),
        )
