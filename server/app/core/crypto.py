"""العمليات المشفرة: إدارة المفاتيح، توقيع والتحقق من JWT، والتجزئة بملح (Pepper)."""

import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings

# تخزين مفتاح توقيع JWT في الذاكرة لتجنب قراءة القرص وتحليل PEM في كل طلب HTTP
_LOCAL_PRIVATE_KEY: ec.EllipticCurvePrivateKey | None = None
_CACHED_PEM_KEY: tuple[str, ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey] | None = None


def _persistent_jwt_key_path() -> Path | None:
    """تحديد مسار حفظ مفتاح توقيع JWT الدائم بجانب قاعدة البيانات لعدم انقطاع الجلسات عند إعادة التشغيل."""
    db_url = settings.database_url
    if ":///" in db_url:
        db_file = db_url.split(":///", 1)[1]
        if db_file and db_file != ":memory:":
            d = Path(db_file).parent
            if d.is_dir() and os.access(d, os.W_OK):
                return d / ".jwt_signing_key.pem"
    data_dir = Path("/data")
    if data_dir.is_dir() and os.access(data_dir, os.W_OK):
        return data_dir / ".jwt_signing_key.pem"
    return None


def get_jwt_private_key() -> ec.EllipticCurvePrivateKey:
    """الحصول على المفتاح الخاص لتوقيع JWT (من الإعدادات أو ملف دائم بجانب قاعدة البيانات)."""
    global _LOCAL_PRIVATE_KEY, _CACHED_PEM_KEY
    key_pem = settings.get_jwt_signing_key()
    if key_pem:
        if _CACHED_PEM_KEY is not None and _CACHED_PEM_KEY[0] == key_pem:
            return _CACHED_PEM_KEY[1]
        loaded = serialization.load_pem_private_key(key_pem.encode("utf-8"), password=None)
        if isinstance(loaded, ec.EllipticCurvePrivateKey):
            _CACHED_PEM_KEY = (key_pem, loaded, loaded.public_key())
            return loaded
        raise ValueError("JWT_SIGNING_KEY must be an EC P-256 private key")

    if _LOCAL_PRIVATE_KEY is None:
        key_path = _persistent_jwt_key_path()
        if key_path is not None and key_path.is_file():
            try:
                loaded = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
                if isinstance(loaded, ec.EllipticCurvePrivateKey):
                    _LOCAL_PRIVATE_KEY = loaded
                    return _LOCAL_PRIVATE_KEY
            except Exception:  # noqa: BLE001
                pass
        _LOCAL_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
        if key_path is not None:
            try:
                pem_bytes = _LOCAL_PRIVATE_KEY.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
                key_path.write_bytes(pem_bytes)
                if os.name != "nt":
                    os.chmod(key_path, 0o600)
            except Exception:  # noqa: BLE001
                pass
    return _LOCAL_PRIVATE_KEY


def get_jwt_public_key() -> ec.EllipticCurvePublicKey:
    """الحصول على المفتاح العام للتحقق من توقيع JWT (مخبأ في الذاكرة)."""
    key_pem = settings.get_jwt_signing_key()
    if key_pem and _CACHED_PEM_KEY is not None and _CACHED_PEM_KEY[0] == key_pem:
        return _CACHED_PEM_KEY[2]
    return get_jwt_private_key().public_key()


def generate_secure_token(nbytes: int = 32) -> str:
    """توليد رمز عشوائي مشفر وآمن (Hex string)."""
    return secrets.token_hex(nbytes)


def hash_with_pepper(token: str, pepper: str | None = None) -> str:
    """تجزئة الرمز عبر SHA-256 مع الملح السري (R-15)."""
    p = pepper if pepper is not None else settings.get_pepper()
    payload = f"{token}:{p}".encode()
    return hashlib.sha256(payload).hexdigest()


def mint_jwt_access_token(
    device_id: str,
    ttl_minutes: int | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[str, int]:
    """إصدار رمز وصول JWT مشفر بـ ES256 (مدة الصلاحية الافتراضية 15 دقيقة)."""
    ttl = ttl_minutes or settings.access_token_ttl_min
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=ttl)
    expires_in_seconds = int((exp - now).total_seconds())

    claims: dict[str, Any] = {
        "sub": device_id,
        "device_id": device_id,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "iss": "sanad-server",
    }
    if extra_claims:
        claims.update(extra_claims)

    priv_key = get_jwt_private_key()
    token = jwt.encode(claims, priv_key, algorithm="ES256")
    return token, expires_in_seconds


def verify_jwt_access_token(token: str) -> dict[str, Any]:
    """التحقق من صحة وصلاحية رمز الوصول JWT."""
    pub_key = get_jwt_public_key()
    try:
        decoded = jwt.decode(
            token,
            pub_key,
            algorithms=["ES256"],
            issuer="sanad-server",
        )
        return decoded
    except jwt.PyJWTError as e:
        raise ValueError(f"Invalid JWT: {e}") from e


def verify_device_signature(pubkey_pem: str, message: bytes, signature_bytes: bytes) -> bool:
    """التحقق من توقيع جهاز الأندرويد بمفتاحه العام في Android Keystore (EC P-256)."""
    try:
        pub_key = serialization.load_pem_public_key(pubkey_pem.encode("utf-8"))
        if not isinstance(pub_key, ec.EllipticCurvePublicKey):
            return False

        pub_key.verify(signature_bytes, message, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, Exception):
        return False


def get_encryption_key() -> bytes:
    """جلب مفتاح التشفير المتناظر AES-256 مع فشل آمن (Fail-Closed) في بيئة الإنتاج."""
    import os
    import sys

    key_str = settings.get_enc_key()
    if key_str:
        if len(key_str) == 64:
            return bytes.fromhex(key_str)
        return hashlib.sha256(key_str.encode("utf-8")).digest()

    is_test_or_dev = (
        settings.app_env in ("test", "development")
        or "PYTEST_CURRENT_TEST" in os.environ
        or "pytest" in sys.modules
    )
    if not is_test_or_dev:
        raise RuntimeError(
            "ENC_KEY or ENC_KEY_FILE must be configured in production (fail-closed R-15)"
        )
    return hashlib.sha256(b"sanad_dev_only_aes_key").digest()


def encrypt_data(data: str | bytes, key: bytes | None = None) -> bytes:
    """تشفير البيانات بتشفير AES-GCM الأصيل مع التحقق من السلامة (R-15)."""
    k = key or get_encryption_key()
    aesgcm = AESGCM(k)
    nonce = secrets.token_bytes(12)
    payload = data.encode("utf-8") if isinstance(data, str) else data
    ciphertext = aesgcm.encrypt(nonce, payload, None)
    return nonce + ciphertext


def decrypt_data(ciphertext: bytes, key: bytes | None = None) -> str:
    """فك تشفير البيانات المشفرة بـ AES-GCM واسترجاع النص الأصلي (R-15)."""
    k = key or get_encryption_key()
    aesgcm = AESGCM(k)
    nonce = ciphertext[:12]
    ct = ciphertext[12:]
    decrypted_bytes = aesgcm.decrypt(nonce, ct, None)
    return decrypted_bytes.decode("utf-8")
