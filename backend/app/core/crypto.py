import base64
import hashlib
import uuid

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(settings.app_secret_key.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def _get_user_fernet(user_id: uuid.UUID | str) -> Fernet:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=str(user_id).encode("utf-8"),
        info=b"itera-user-secret-v1",
    )
    derived = hkdf.derive(settings.app_secret_key.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_secret(plaintext: str, *, user_id: uuid.UUID | str | None = None) -> str:
    """Encrypt a secret string with Fernet (per-user HKDF key when user_id is provided)."""
    if not plaintext:
        return ""
    fernet = _get_user_fernet(user_id) if user_id is not None else _get_fernet()
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, *, user_id: uuid.UUID | str | None = None) -> str:
    """Decrypt a Fernet-encrypted secret string with transparent legacy fallback."""
    if not ciphertext:
        return ""
    token = ciphertext.encode("utf-8")
    if user_id is not None:
        try:
            return _get_user_fernet(user_id).decrypt(token).decode("utf-8")
        except InvalidToken:
            pass
    return _get_fernet().decrypt(token).decode("utf-8")


def mask_secret(plaintext: str) -> str:
    """Return a masked representation of a secret (e.g. sk-...1234)."""
    if not plaintext:
        return ""
    if len(plaintext) <= 6:
        return "*" * len(plaintext)
    if len(plaintext) <= 10:
        return f"{plaintext[:2]}...{plaintext[-2:]}"
    return f"{plaintext[:3]}...{plaintext[-4:]}"


def sign_oauth_state(payload: str = "google_calendar") -> str:
    """Generate a time-limited signed OAuth2 state token."""
    return _get_fernet().encrypt(payload.encode("utf-8")).decode("utf-8")


def verify_oauth_state(
    state: str, *, ttl: int = 600, expected_purpose: str | None = None
) -> bool:
    """Verify a Fernet-signed OAuth2 state token within TTL seconds."""
    if not state:
        return False
    try:
        decrypted = _get_fernet().decrypt(state.encode("utf-8"), ttl=ttl).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError):
        return False
    return expected_purpose is None or decrypted == expected_purpose


def sign_user_oauth_state(purpose: str, user_id: uuid.UUID | str) -> str:
    """Generate a time-limited signed OAuth2 state token bound to a user_id."""
    return sign_oauth_state(f"{purpose}:{user_id}")


def verify_user_oauth_state(
    state: str, *, expected_purpose: str, ttl: int = 600
) -> uuid.UUID | None:
    """Verify a user-bound OAuth2 state token and return the embedded user_id."""
    if not state:
        return None
    try:
        decrypted = _get_fernet().decrypt(state.encode("utf-8"), ttl=ttl).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError):
        return None
    prefix = f"{expected_purpose}:"
    if not decrypted.startswith(prefix):
        return None
    raw_uid = decrypted[len(prefix) :]
    try:
        return uuid.UUID(raw_uid)
    except ValueError:
        return None
