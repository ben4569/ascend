import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError, VerificationError



_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except VerificationError:
        return True


# Used to perform equivalent Argon2 work when an account
# does not exist or does not have a password.
DUMMY_PASSWORD_HASH = _password_hasher.hash(
    secrets.token_urlsafe(32)
)
