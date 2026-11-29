"""Bootstrap pierwszego admina: `python -m bot_core.accounts create-admin --login …`."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from bot_core.accounts.store import AccountStore
from bot_core.config import Settings


def _default_db_path() -> str:
    settings = Settings()
    return settings.accounts_db_path


def create_admin(login: str, database_path: str, password: str | None = None) -> int:
    store = AccountStore(database_path)
    if store.count() > 0 and store.get_by_login(login) is not None:
        print("Konto o tym loginie już istnieje.", file=sys.stderr)
        return 1
    if password is None:
        password = getpass.getpass("Hasło admina: ")
        confirm = getpass.getpass("Powtórz hasło: ")
        if password != confirm:
            print("Hasła się nie zgadzają.", file=sys.stderr)
            return 1
    try:
        account = store.create_account(login, password, "admin", must_change_password=False)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Utworzono admina {account.login} ({account.id}) w {database_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bot_core.accounts")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-admin", help="Utwórz konto administratora")
    create.add_argument("--login", required=True)
    create.add_argument(
        "--database",
        default=None,
        help="Ścieżka SQLite (domyślnie BOT_CORE_ACCOUNTS_DB_PATH)",
    )

    args = parser.parse_args(argv)
    if args.command == "create-admin":
        db_path = args.database or _default_db_path()
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        return create_admin(args.login, db_path)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
