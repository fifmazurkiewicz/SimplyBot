"""Limit prób logowania (per login i per IP)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from bot_core.accounts import db


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _parse(iso: str | None) -> datetime | None:
    if not iso:
        return None
    return datetime.fromisoformat(iso)


class LoginRateLimiter:
    def __init__(self, database_path: str, *, max_attempts: int, lockout_minutes: int) -> None:
        self._path = database_path
        self._max = max_attempts
        self._lockout = lockout_minutes

    def check(self, key: str) -> int | None:
        """Zwraca sekundy do odblokowania albo None gdy wolno próbować."""
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT failures, locked_until FROM login_attempts WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        locked = _parse(row["locked_until"])
        now = _utcnow()
        if locked is not None and locked > now:
            return max(1, int((locked - now).total_seconds()))
        return None

    def register_failure(self, key: str) -> None:
        """Zwiększa licznik; po `max` nieudanych ustawia blokadę na kolejne próby."""
        now = _utcnow()
        with db.connection(self._path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT failures, locked_until FROM login_attempts WHERE key = ?",
                (key,),
            ).fetchone()
            locked = _parse(row["locked_until"]) if row else None
            if locked is not None and locked > now:
                return
            failures = int(row["failures"]) + 1 if row else 1
            locked_until: str | None = None
            if failures >= self._max:
                until = now + timedelta(minutes=self._lockout)
                locked_until = _iso(until)
                failures = 0
            conn.execute(
                "INSERT INTO login_attempts (key, failures, locked_until, updated_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET "
                "failures = excluded.failures, "
                "locked_until = excluded.locked_until, "
                "updated_at = excluded.updated_at",
                (key, failures, locked_until, _iso(now)),
            )

    def clear(self, key: str) -> None:
        with db.connection(self._path) as conn:
            conn.execute("DELETE FROM login_attempts WHERE key = ?", (key,))
