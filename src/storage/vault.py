"""Encrypted local credentials vault backed by Argon2id and AES-256-GCM."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

from storage.secrets import (
    VAULT_FORMAT_VERSION,
    Argon2Params,
    VaultEnvelope,
    VaultFormatError,
    VaultLockedError,
    decrypt_vault_payload,
    derive_vault_key,
    encrypt_vault_payload,
    generate_nonce,
    generate_salt,
    parse_vault_envelope,
)

logger = logging.getLogger(__name__)


def _validate_credentials(username: str, password: str) -> tuple[str, str]:
    if not isinstance(username, str) or not username.strip():
        raise ValueError("username cannot be empty")
    if not isinstance(password, str) or not password:
        raise ValueError("password cannot be empty")
    return username.strip(), password


def _encode_credentials(username: str, password: str) -> bytes:
    return json.dumps(
        {"username": username, "password": password},
        separators=(",", ":"),
    ).encode("utf-8")


def _decode_credentials(plaintext: bytes) -> tuple[str, str]:
    try:
        payload = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VaultFormatError("Invalid decrypted vault payload") from exc

    if not isinstance(payload, dict):
        raise VaultFormatError("Invalid decrypted vault payload structure")

    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not username.strip():
        raise VaultFormatError("Missing or invalid username in vault payload")
    if not isinstance(password, str) or not password:
        raise VaultFormatError("Missing or invalid password in vault payload")
    return username.strip(), password


def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target_path.parent,
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(data)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


class EncryptedCredentialsVault:
    """Manages encrypted username/password storage in a local vault.enc file."""

    def __init__(self, vault_path: Path, kdf_params: Argon2Params | None = None) -> None:
        self._vault_path = Path(vault_path)
        self._default_kdf_params = kdf_params if kdf_params is not None else Argon2Params()
        self._key: bytearray | None = None
        self._salt: bytes | None = None
        self._active_kdf_params: Argon2Params | None = None

    @property
    def vault_path(self) -> Path:
        return self._vault_path

    @property
    def exists(self) -> bool:
        return self._vault_path.is_file()

    @property
    def is_unlocked(self) -> bool:
        return self._key is not None

    def create(self, master_password: str, username: str, password: str) -> None:
        """Create or overwrite vault.enc with credentials encrypted under master_password."""
        clean_user, clean_password = _validate_credentials(username, password)
        salt = generate_salt()
        key = derive_vault_key(master_password, salt, self._default_kdf_params)

        self._set_unlocked_state(key=key, salt=salt, kdf_params=self._default_kdf_params)
        self._write_credentials(clean_user, clean_password)
        logger.info("Encrypted credentials vault created")

    def unlock(self, master_password: str) -> None:
        """Derive the vault key from master_password and verify it against vault.enc."""
        envelope = self._read_envelope()
        key = derive_vault_key(master_password, envelope.salt, envelope.kdf_params)
        plaintext = decrypt_vault_payload(
            key=key,
            nonce=envelope.nonce,
            ciphertext=envelope.ciphertext,
            associated_data=envelope.aad_bytes(),
        )
        _decode_credentials(plaintext)
        self._set_unlocked_state(key=key, salt=envelope.salt, kdf_params=envelope.kdf_params)
        logger.info("Encrypted credentials vault unlocked")

    def save(self, username: str, password: str) -> None:
        """Encrypt and atomically persist updated credentials using the unlocked vault key."""
        if self._key is None or self._salt is None or self._active_kdf_params is None:
            raise VaultLockedError("Vault must be unlocked before saving credentials")
        clean_user, clean_password = _validate_credentials(username, password)
        self._write_credentials(clean_user, clean_password)
        logger.info("Encrypted credentials vault updated")

    def load(self) -> tuple[str, str]:
        """Decrypt and return (username, password) from vault.enc."""
        if self._key is None:
            raise VaultLockedError("Vault must be unlocked before loading credentials")
        envelope = self._read_envelope()
        plaintext = decrypt_vault_payload(
            key=bytes(self._key),
            nonce=envelope.nonce,
            ciphertext=envelope.ciphertext,
            associated_data=envelope.aad_bytes(),
        )
        return _decode_credentials(plaintext)

    def lock(self) -> None:
        """Clear derived key material from memory."""
        if self._key is not None:
            self._key[:] = b"\x00" * len(self._key)
        self._key = None
        self._salt = None
        self._active_kdf_params = None
        logger.info("Encrypted credentials vault locked")

    def _set_unlocked_state(self, key: bytes, salt: bytes, kdf_params: Argon2Params) -> None:
        if self._key is not None:
            self._key[:] = b"\x00" * len(self._key)
        self._key = bytearray(key)
        self._salt = salt
        self._active_kdf_params = kdf_params

    def _read_envelope(self) -> VaultEnvelope:
        try:
            raw = self._vault_path.read_bytes()
        except FileNotFoundError as exc:
            raise VaultFormatError("Vault file does not exist") from exc
        return parse_vault_envelope(raw)

    def _write_credentials(self, username: str, password: str) -> None:
        if self._key is None or self._salt is None or self._active_kdf_params is None:
            raise VaultLockedError("Vault must be unlocked before writing credentials")

        nonce = generate_nonce()
        header_envelope = VaultEnvelope(
            version=VAULT_FORMAT_VERSION,
            kdf_params=self._active_kdf_params,
            salt=self._salt,
            nonce=nonce,
            ciphertext=b"",
        )
        ciphertext = encrypt_vault_payload(
            key=bytes(self._key),
            nonce=nonce,
            plaintext=_encode_credentials(username, password),
            associated_data=header_envelope.aad_bytes(),
        )
        full_envelope = VaultEnvelope(
            version=VAULT_FORMAT_VERSION,
            kdf_params=self._active_kdf_params,
            salt=self._salt,
            nonce=nonce,
            ciphertext=ciphertext,
        )
        _atomic_write_bytes(self._vault_path, full_envelope.to_bytes())
