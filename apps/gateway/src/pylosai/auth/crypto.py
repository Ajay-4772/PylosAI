"""API key hashing and AES-256-GCM encryption for provider credentials."""

import hashlib
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def hash_api_key(raw_key: str) -> str:
    """Return the SHA-256 hex digest of a raw API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key(prefix: str = "pyl_live_") -> tuple[str, str, str]:
    """Generate a new API key and return (raw_key, key_prefix, key_hash)."""
    token = secrets.token_urlsafe(32)
    raw_key = f"{prefix}{token}"
    key_prefix = raw_key[:16]
    return raw_key, key_prefix, hash_api_key(raw_key)


def derive_aes_key(secret: str) -> bytes:
    """Derive a 32-byte AES-256 key from the configured application secret."""
    return hashlib.sha256(secret.encode("utf-8")).digest()


def encrypt_secret(plaintext: str, key: bytes) -> tuple[bytes, bytes]:
    """Encrypt plaintext with AES-256-GCM and return (ciphertext, nonce)."""
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return ciphertext, nonce


def decrypt_secret(ciphertext: bytes, nonce: bytes, key: bytes) -> str:
    """Decrypt AES-256-GCM ciphertext back to plaintext."""
    plaintext_bytes = AESGCM(key).decrypt(nonce, ciphertext, None)
    return plaintext_bytes.decode("utf-8")
