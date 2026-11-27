import pytest

from backend.auth import (
    AuthError,
    hash_password,
    normalize_username,
    validate_password,
    validate_username,
    verify_password,
)
from backend.payments import amount_to_cents, cents_to_amount


def test_password_hash_roundtrip():
    stored = hash_password("correct horse battery staple")
    assert stored.startswith("scrypt$")
    assert verify_password("correct horse battery staple", stored)
    assert not verify_password("wrong password", stored)


def test_password_hash_uses_random_salt():
    first = hash_password("same-password")
    second = hash_password("same-password")
    assert first != second
    assert verify_password("same-password", first)
    assert verify_password("same-password", second)


def test_password_rejects_bad_hash():
    assert not verify_password("password", "not-a-valid-hash")
    assert not verify_password("password", "md5$aa$bb")


def test_username_validation():
    assert validate_username("User_123") == "User_123"
    assert normalize_username("Admin") == "admin"
    for value in ("ab", "a" * 21, "中文账号", "has space", "bad-name"):
        with pytest.raises(AuthError):
            validate_username(value)


def test_password_validation():
    assert validate_password("12345678") == "12345678"
    with pytest.raises(AuthError):
        validate_password("short")
    with pytest.raises(AuthError):
        validate_password("x" * 65)


def test_amount_conversion_is_decimal():
    assert amount_to_cents("9.90") == 990
    assert amount_to_cents("0.01") == 1
    assert amount_to_cents("59") == 5900
    assert cents_to_amount(990) == "9.90"
    for value in ("", "1.234", "-1", "abc", "1e2"):
        with pytest.raises(Exception):
            amount_to_cents(value)
