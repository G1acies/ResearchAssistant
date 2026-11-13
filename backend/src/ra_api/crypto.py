import base64
import hashlib
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from ra_api.config import get_settings


class SecretDecryptionError(RuntimeError):
    pass


def _derive_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _load_or_create_key_file(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path.read_bytes().strip()

    key = Fernet.generate_key()
    path.write_bytes(key)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return key


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    if settings.secret_key:
        key = _derive_key(settings.secret_key)
    else:
        key = _load_or_create_key_file(settings.data_dir / "secret.key")
    return Fernet(key)


def encrypt_api_key(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_api_key(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretDecryptionError(
            "无法解密 Provider API Key。请检查 RA_SECRET_KEY 或 data/secret.key 是否变化。"
        ) from exc


def mask_api_key(plaintext: str) -> str:
    if not plaintext:
        return "未设置"
    if len(plaintext) <= 8:
        return "••••"
    return f"{plaintext[:3]}…{plaintext[-4:]}"
