import pytest

from routes.auth import validate_password
from utils.passwords import (
    hash_password,
    verify_password,
    password_needs_rehash,
)


@pytest.mark.parametrize(
    "password",
    [
        "short",
        "12345678901234",
        "",
    ],
)
def test_rejects_passwords_under_15_characters(password):
    assert validate_password(password) is not None


def test_accepts_15_character_password():
    assert validate_password("123456789012345") is None


def test_accepts_spaces_in_passphrases():
    assert validate_password("correct horse battery staple") is None


def test_accepts_unicode_password():
    assert validate_password("my secure password 🔐 2026") is None


def test_rejects_password_over_128_characters():
    assert validate_password("a" * 129) is not None


def test_accepts_password_at_128_characters():
    assert validate_password("a" * 128) is None


def test_rejects_non_string_password():
    assert validate_password(None) is not None


def test_rejects_invalid_unicode():
    assert validate_password("\ud800") is not None


def test_password_hashing_and_verification():
    password = "correct horse battery staple"

    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert verify_password(password, password_hash)
    assert not verify_password("wrong password", password_hash)
    assert password_needs_rehash(password_hash) is False
