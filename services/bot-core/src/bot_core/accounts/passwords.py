"""Hashowanie haseł Argon2id (OWASP); nigdy nie logować jawnego hasła."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

# Parametry zbliżone do OWASP (argon2-cffi domyślne + jawny typ).
_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32)

# Krótka lokalna lista popularnych haseł (MVP; bez zewnętrznego słownika).
_COMMON = frozenset(
    {
        "password",
        "password123",
        "password1234",
        "123456789012",
        "qwertyuiopas",
        "adminadmin12",
        "letmeinletmein",
        "changeme1234",
        "simplybot123",
        "welcome12345",
    }
)

MIN_PASSWORD_LENGTH = 12


def validate_password_policy(password: str) -> str | None:
    """Zwraca komunikat błędu albo None gdy OK. Nie logować `password`."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków"
    if password.lower() in _COMMON:
        return "hasło jest zbyt popularne"
    return None


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _HASHER.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True
