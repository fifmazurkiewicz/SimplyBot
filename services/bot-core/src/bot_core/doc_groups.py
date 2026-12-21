"""Grupy dokumentów użytkowników: własność i członkostwo (D-125).

Treść i indeks grup żyją w Raggerze; tu jest tylko rejestr nazw oraz kto ma dostęp. Domyślna
grupa ``simplybot`` (D-62) jest wiedzą bazową: czytają ją wszyscy, zarządza nią admin.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from bot_core.accounts import db
from bot_core.accounts.store import Account

DEFAULT_GROUP = "simplybot"
MAX_OWNED_GROUPS = 10
MAX_NAME_CHARS = 80
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

Access = Literal["admin", "owner", "member", "default"]


class DocGroupError(Exception):
    def __init__(self, code: str, *, status_code: int = 422) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class DocGroup:
    group_id: str
    name: str
    access: Access  # rola wywołującego; dla listy admina zawsze "admin"


@dataclass(frozen=True)
class Member:
    account_id: str
    login: str
    role: Literal["owner", "member"]


def slugify(name: str) -> str:
    """Nazwa → slug Raggera (``^[a-z0-9]+(-[a-z0-9]+)*$``); polskie znaki bez ogonków."""
    folded = unicodedata.normalize("NFKD", name.replace("ł", "l").replace("Ł", "L"))
    ascii_name = folded.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")[:60].strip("-")
    if not _SLUG.fullmatch(slug):
        raise DocGroupError("invalid_name")
    return slug


def _now() -> str:
    return datetime.now(UTC).isoformat()


class DocGroupStore:
    def __init__(self, database_path: str) -> None:
        self._path = database_path
        db.init_database(database_path)
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO doc_groups (group_id, name, created_at) VALUES (?, ?, ?)",
                (DEFAULT_GROUP, DEFAULT_GROUP, _now()),
            )

    # --- dostęp -------------------------------------------------------------------------------

    def access(self, account: Account, group_id: str) -> Access | None:
        """Rola konta w grupie albo ``None`` (brak grupy i brak dostępu są nieodróżnialne)."""
        with db.connection(self._path) as conn:
            if (
                conn.execute("SELECT 1 FROM doc_groups WHERE group_id = ?", (group_id,)).fetchone()
                is None
            ):
                return None
            if account.role == "admin":
                return "admin"
            row = conn.execute(
                "SELECT role FROM doc_group_members WHERE group_id = ? AND account_id = ?",
                (group_id, account.id),
            ).fetchone()
        if row is not None:
            return "owner" if row["role"] == "owner" else "member"
        return "default" if group_id == DEFAULT_GROUP else None

    def can_search(self, account: Account, group_id: str) -> bool:
        return self.access(account, group_id) is not None

    def can_manage(self, account: Account, group_id: str) -> bool:
        """Dodawanie członków i wgrywanie dokumentów: właściciel lub admin."""
        return self.access(account, group_id) in ("admin", "owner")

    # --- grupy --------------------------------------------------------------------------------

    def list_for(self, account: Account) -> list[DocGroup]:
        with db.connection(self._path) as conn:
            if account.role == "admin":
                rows = conn.execute(
                    "SELECT group_id, name FROM doc_groups ORDER BY group_id != ?, name",
                    (DEFAULT_GROUP,),
                ).fetchall()
                return [DocGroup(r["group_id"], r["name"], "admin") for r in rows]
            rows = conn.execute(
                "SELECT g.group_id, g.name, m.role FROM doc_groups g "
                "LEFT JOIN doc_group_members m ON m.group_id = g.group_id AND m.account_id = ? "
                "WHERE m.account_id IS NOT NULL OR g.group_id = ? "
                "ORDER BY g.group_id != ?, g.name",
                (account.id, DEFAULT_GROUP, DEFAULT_GROUP),
            ).fetchall()
        return [
            DocGroup(r["group_id"], r["name"], r["role"] if r["role"] else "default") for r in rows
        ]

    def create(self, account: Account, name: str, *, group_id: str | None = None) -> DocGroup:
        name = name.strip()
        if not name or len(name) > MAX_NAME_CHARS:
            raise DocGroupError("invalid_name")
        slug = group_id or slugify(name)
        if slug == DEFAULT_GROUP:
            raise DocGroupError("group_exists", status_code=409)
        with db.connection(self._path) as conn:
            owned = conn.execute(
                "SELECT COUNT(*) AS n FROM doc_group_members "
                "WHERE account_id = ? AND role = 'owner'",
                (account.id,),
            ).fetchone()["n"]
            if owned >= MAX_OWNED_GROUPS:
                raise DocGroupError("group_limit_exceeded", status_code=409)
            try:
                conn.execute(
                    "INSERT INTO doc_groups (group_id, name, created_at) VALUES (?, ?, ?)",
                    (slug, name, _now()),
                )
            except sqlite3.IntegrityError:
                raise DocGroupError("group_exists", status_code=409) from None
            conn.execute(
                "INSERT INTO doc_group_members (group_id, account_id, role, added_at) "
                "VALUES (?, ?, 'owner', ?)",
                (slug, account.id, _now()),
            )
        return DocGroup(slug, name, "owner")

    def check_create(self, account: Account, name: str) -> str:
        """Waliduje nazwę i limity przed wywołaniem Raggera; zwraca slug."""
        name = name.strip()
        if not name or len(name) > MAX_NAME_CHARS:
            raise DocGroupError("invalid_name")
        slug = slugify(name)
        with db.connection(self._path) as conn:
            if (
                slug == DEFAULT_GROUP
                or conn.execute("SELECT 1 FROM doc_groups WHERE group_id = ?", (slug,)).fetchone()
            ):
                raise DocGroupError("group_exists", status_code=409)
            owned = conn.execute(
                "SELECT COUNT(*) AS n FROM doc_group_members "
                "WHERE account_id = ? AND role = 'owner'",
                (account.id,),
            ).fetchone()["n"]
        if owned >= MAX_OWNED_GROUPS:
            raise DocGroupError("group_limit_exceeded", status_code=409)
        return slug

    def delete(self, group_id: str) -> None:
        if group_id == DEFAULT_GROUP:
            raise DocGroupError("default_group_protected", status_code=409)
        with db.connection(self._path) as conn:
            conn.execute("DELETE FROM doc_groups WHERE group_id = ?", (group_id,))
            conn.execute("DELETE FROM account_doc_group_default WHERE group_id = ?", (group_id,))

    def all_with_members(self) -> list[tuple[DocGroup, list[Member]]]:
        out: list[tuple[DocGroup, list[Member]]] = []
        with db.connection(self._path) as conn:
            groups = conn.execute(
                "SELECT group_id, name FROM doc_groups ORDER BY group_id != ?, name",
                (DEFAULT_GROUP,),
            ).fetchall()
            for g in groups:
                out.append(
                    (
                        DocGroup(g["group_id"], g["name"], "admin"),
                        self._members(conn, g["group_id"]),
                    )
                )
        return out

    # --- członkowie ---------------------------------------------------------------------------

    @staticmethod
    def _members(conn: sqlite3.Connection, group_id: str) -> list[Member]:
        rows = conn.execute(
            "SELECT m.account_id, a.login, m.role FROM doc_group_members m "
            "JOIN accounts a ON a.id = m.account_id WHERE m.group_id = ? "
            "ORDER BY m.role != 'owner', a.login COLLATE NOCASE",
            (group_id,),
        ).fetchall()
        return [Member(r["account_id"], r["login"], r["role"]) for r in rows]

    def members(self, group_id: str) -> list[Member]:
        with db.connection(self._path) as conn:
            return self._members(conn, group_id)

    def add_member(self, group_id: str, account_id: str) -> None:
        if group_id == DEFAULT_GROUP:
            raise DocGroupError("default_group_protected", status_code=409)
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO doc_group_members (group_id, account_id, role, added_at) "
                "VALUES (?, ?, 'member', ?)",
                (group_id, account_id, _now()),
            )

    def remove_member(self, group_id: str, account_id: str) -> bool:
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT role FROM doc_group_members WHERE group_id = ? AND account_id = ?",
                (group_id, account_id),
            ).fetchone()
            if row is None:
                return False
            if row["role"] == "owner":
                raise DocGroupError("owner_not_removable", status_code=409)
            conn.execute(
                "DELETE FROM doc_group_members WHERE group_id = ? AND account_id = ?",
                (group_id, account_id),
            )
            conn.execute(
                "DELETE FROM account_doc_group_default WHERE account_id = ? AND group_id = ?",
                (account_id, group_id),
            )
        return True

    # --- domyślna grupa konta (Ustawienia) ----------------------------------------------------

    def default_for(self, account: Account) -> str:
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT group_id FROM account_doc_group_default WHERE account_id = ?",
                (account.id,),
            ).fetchone()
        if row is not None and self.can_search(account, row["group_id"]):
            return str(row["group_id"])
        return DEFAULT_GROUP

    def set_default(self, account: Account, group_id: str) -> None:
        if not self.can_search(account, group_id):
            raise DocGroupError("group_not_found", status_code=404)
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT INTO account_doc_group_default (account_id, group_id) VALUES (?, ?) "
                "ON CONFLICT(account_id) DO UPDATE SET group_id = excluded.group_id",
                (account.id, group_id),
            )
