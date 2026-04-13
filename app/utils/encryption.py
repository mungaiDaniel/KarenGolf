"""
app/utils/encryption.py

AES-256-GCM Encryption Utility — Karen Country Club Junior Golf Platform
=========================================================================

Provides application-layer field-level encryption for Student PII before
it is persisted to PostgreSQL.

Why AES-GCM?
  - Authenticated Encryption: the GCM tag guarantees integrity AND
    confidentiality in one pass (no separate HMAC needed).
  - NIST SP 800-38D / FIPS 197 compliant.
  - Each encrypt() call uses a fresh 96-bit random nonce — identical
    plaintext produces different ciphertext every time.

Key Management:
  - The 256-bit key is loaded from the PII_ENCRYPTION_KEY env variable as
    a base64-encoded string: base64.b64encode(os.urandom(32))
  - NEVER hardcode the key. A dev fallback (os.urandom(32)) is intentionally
    ephemeral — data encrypted with it cannot be recovered after restart
    and will only be used if the env var is missing.

Wire-format (base64 of):
  [ nonce (12 bytes) | ciphertext+tag (variable) ]

Usage:
    from app.utils.encryption import encrypt_pii, decrypt_pii

    ciphertext = encrypt_pii("John Doe")
    plaintext  = decrypt_pii(ciphertext)

SQLAlchemy TypeDecorator: EncryptedString
    Drop-in replacement for String columns that transparently
    encrypts on write and decrypts on read.

    class User(db.Model):
        full_name = Column(EncryptedString(200), nullable=False)

IMPORTANT — unique constraint on encrypted columns:
    Because AES-GCM uses a random nonce, two encryptions of the same
    plaintext produce different ciphertext. PostgreSQL unique indexes
    on encrypted columns DO NOT enforce plaintext uniqueness.
    Uniqueness for `email` must be enforced at the application layer
    (query + decrypt loop or HMAC blind index).
    See: https://ciphersweet.paragonie.com/blind-index
"""

import os
import base64
import logging

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy.types import TypeDecorator, Text

log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
#  KEY LOADING
# ─────────────────────────────────────────────────────────────────────────────

def _load_key() -> bytes:
    """
    Load the 256-bit AES key from PII_ENCRYPTION_KEY environment variable.
    The env var must be a base64-encoded 32-byte value:
        python -c "import os, base64; print(base64.b64encode(os.urandom(32)).decode())"

    Falls back to a random ephemeral key in development (data lost on restart).
    Logs a critical warning in that case so it cannot be missed.
    """
    raw = os.environ.get('PII_ENCRYPTION_KEY', '')
    if raw:
        try:
            key = base64.b64decode(raw)
            if len(key) != 32:
                raise ValueError(f"PII_ENCRYPTION_KEY must decode to 32 bytes, got {len(key)}")
            return key
        except Exception as e:
            raise RuntimeError(f"Cannot load PII_ENCRYPTION_KEY: {e}") from e
    else:
        log.critical(
            "PII_ENCRYPTION_KEY is not set. Using ephemeral random key — "
            "ALL encrypted data will be UNRECOVERABLE after restart. "
            "Set PII_ENCRYPTION_KEY in your environment immediately."
        )
        return os.urandom(32)


# Module-level key — loaded once at import time.
_KEY: bytes = _load_key()


# ─────────────────────────────────────────────────────────────────────────────
#  CORE FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def encrypt_pii(plaintext: str) -> str:
    """
    Encrypt a PII string with AES-256-GCM.

    Args:
        plaintext: the raw PII value (e.g. "Jane Doe", "jane@example.com")

    Returns:
        base64-encoded string: nonce (12 bytes) + ciphertext+tag

    Returns the original value unchanged if plaintext is None or empty.
    """
    if not plaintext:
        return plaintext

    aesgcm = AESGCM(_KEY)
    nonce  = os.urandom(12)                                    # 96-bit nonce — GCM standard
    ct     = aesgcm.encrypt(nonce, plaintext.encode('utf-8'), None)   # None = no AAD
    return base64.b64encode(nonce + ct).decode('utf-8')


def decrypt_pii(ciphertext: str) -> str:
    """
    Decrypt an AES-256-GCM encrypted PII string.

    Args:
        ciphertext: base64-encoded nonce+ciphertext produced by encrypt_pii()

    Returns:
        Decrypted plaintext string.

    Returns the original value unchanged if ciphertext is None or empty.
    Raises ValueError on decryption failure (wrong key, tampered data).
    """
    if not ciphertext:
        return ciphertext

    try:
        raw    = base64.b64decode(ciphertext)
        nonce  = raw[:12]
        ct     = raw[12:]
        aesgcm = AESGCM(_KEY)
        return aesgcm.decrypt(nonce, ct, None).decode('utf-8')
    except Exception as e:
        raise ValueError(f"PII decryption failed — data may be corrupted or key may have changed: {e}") from e


# ─────────────────────────────────────────────────────────────────────────────
#  SQLALCHEMY TYPE DECORATOR
# ─────────────────────────────────────────────────────────────────────────────

class EncryptedString(TypeDecorator):
    """
    SQLAlchemy column type that transparently encrypts on write
    and decrypts on read using AES-256-GCM.

    Usage:
        full_name = Column(EncryptedString(200), nullable=False)

    The `length` argument controls the underlying VARCHAR length.
    Encrypted values are significantly longer than plaintext — use
    at least 3× the expected plaintext length as the column size,
    minimum 300 characters.

    NOTE: PostgreSQL UNIQUE constraints on EncryptedString columns do NOT
    enforce plaintext uniqueness (random nonce means same input → different
    ciphertext). Enforce via application-layer unique checks.
    """

    impl     = Text       # Store as TEXT to accommodate variable ciphertext lengths
    cache_ok = True

    def __init__(self, length: int = 500, **kwargs):
        # `length` is accepted for API compatibility but TEXT has no fixed length
        super().__init__(**kwargs)

    def process_bind_param(self, value, dialect):
        """Called when writing to the database — encrypt."""
        if value is None:
            return None
        return encrypt_pii(str(value))

    def process_result_value(self, value, dialect):
        """Called when reading from the database — decrypt."""
        if value is None:
            return None
        return decrypt_pii(value)

    def copy(self, **kwargs):
        return EncryptedString(**kwargs)
