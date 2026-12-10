"""Secure credential storage via system keyring and Argon2id/AES-256-GCM vault primitives."""

from __future__ import annotations

import base64
import binascii
import json
import os
from dataclasses import dataclass
from typing import Protocol

import keyring
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from keyring.errors import PasswordDeleteError

from core.config import settings

VAULT_FORMAT_VERSION = 1
VAULT_KDF_ALGORITHM = "argon2id"
VAULT_SALT_BYTES = 16
VAULT_NONCE_BYTES = 12
VAULT_KEY_BYTES = 32
AES_GCM_TAG_BYTES = 16

MIN_MEMORY_COST_KIB = 8192
MAX_MEMORY_COST_KIB = 1024 * 1024
MIN_TIME_COST = 1
MAX_TIME_COST = 100
MIN_PARALLELISM = 1
MAX_PARALLELISM = 16


class VaultError(Exception):
    """Base error for encrypted credential vault operations."""


class VaultLockedError(VaultError):
    """Raised when an operation requires an unlocked vault."""


class VaultDecryptionError(VaultError):
    """Raised when vault decryption or authentication fails."""


class VaultFormatError(VaultError):
    """Raised when vault metadata, version, or KDF parameters are invalid."""


@dataclass(frozen=True, slots=True)
class Argon2Params:
    """Validated Argon2id key-derivation parameters."""

    memory_cost: int = 65536
    time_cost: int = 3
    parallelism: int = 1

    def __post_init__(self) -> None:
        _validate_int_range(
            self.memory_cost, MIN_MEMORY_COST_KIB, MAX_MEMORY_COST_KIB, "memory_cost"
        )
        _validate_int_range(self.time_cost, MIN_TIME_COST, MAX_TIME_COST, "time_cost")
        _validate_int_range(self.parallelism, MIN_PARALLELISM, MAX_PARALLELISM, "parallelism")


def _validate_int_range(value: object, minimum: int, maximum: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise VaultFormatError(f"Invalid KDF parameter: {field_name}")
    if value < minimum or value > maximum:
        raise VaultFormatError(f"Out-of-range KDF parameter: {field_name}")
    return value


@dataclass(frozen=True, slots=True)
class VaultEnvelope:
    """Parsed representation of the on-disk vault.enc structure."""

    version: int
    kdf_params: Argon2Params
    salt: bytes
    nonce: bytes
    ciphertext: bytes

    def aad_bytes(self) -> bytes:
        """Return canonical header bytes bound as AES-GCM associated data."""
        header = {
            "version": self.version,
            "kdf": {
                "algorithm": VAULT_KDF_ALGORITHM,
                "memory_cost": self.kdf_params.memory_cost,
                "time_cost": self.kdf_params.time_cost,
                "parallelism": self.kdf_params.parallelism,
            },
            "salt": base64.b64encode(self.salt).decode("ascii"),
        }
        return json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def to_bytes(self) -> bytes:
        """Serialize envelope to UTF-8 JSON bytes for vault.enc."""
        payload = {
            "version": self.version,
            "kdf": {
                "algorithm": VAULT_KDF_ALGORITHM,
                "memory_cost": self.kdf_params.memory_cost,
                "time_cost": self.kdf_params.time_cost,
                "parallelism": self.kdf_params.parallelism,
            },
            "salt": base64.b64encode(self.salt).decode("ascii"),
            "nonce": base64.b64encode(self.nonce).decode("ascii"),
            "ciphertext": base64.b64encode(self.ciphertext).decode("ascii"),
        }
        return json.dumps(payload, sort_keys=True, indent=2).encode("utf-8")


def generate_salt() -> bytes:
    """Generate a cryptographically random Argon2id salt."""
    return os.urandom(VAULT_SALT_BYTES)


def generate_nonce() -> bytes:
    """Generate a cryptographically random AES-256-GCM nonce."""
    return os.urandom(VAULT_NONCE_BYTES)


def derive_vault_key(master_password: str, salt: bytes, params: Argon2Params) -> bytes:
    """Derive a 256-bit AES key from master_password using Argon2id."""
    if not isinstance(master_password, str) or not master_password:
        raise ValueError("master_password cannot be empty")
    if not isinstance(salt, bytes) or len(salt) != VAULT_SALT_BYTES:
        raise VaultFormatError("Invalid vault salt length")
    if not isinstance(params, Argon2Params):
        raise VaultFormatError("Invalid KDF parameters")

    kdf = Argon2id(
        salt=salt,
        length=VAULT_KEY_BYTES,
        iterations=params.time_cost,
        lanes=params.parallelism,
        memory_cost=params.memory_cost,
    )
    return kdf.derive(master_password.encode("utf-8"))


def encrypt_vault_payload(
    key: bytes,
    nonce: bytes,
    plaintext: bytes,
    associated_data: bytes = b"",
) -> bytes:
    """Encrypt plaintext with AES-256-GCM and bind associated_data."""
    if len(key) != VAULT_KEY_BYTES:
        raise VaultFormatError("Invalid vault encryption key length")
    if len(nonce) != VAULT_NONCE_BYTES:
        raise VaultFormatError("Invalid vault nonce length")
    return AESGCM(key).encrypt(nonce, plaintext, associated_data)


def decrypt_vault_payload(
    key: bytes,
    nonce: bytes,
    ciphertext: bytes,
    associated_data: bytes = b"",
) -> bytes:
    """Decrypt AES-256-GCM ciphertext and verify authentication tag."""
    if len(key) != VAULT_KEY_BYTES:
        raise VaultFormatError("Invalid vault decryption key length")
    if len(nonce) != VAULT_NONCE_BYTES:
        raise VaultFormatError("Invalid vault nonce length")
    if len(ciphertext) < AES_GCM_TAG_BYTES:
        raise VaultFormatError("Invalid vault ciphertext length")
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, associated_data)
    except InvalidTag as exc:
        raise VaultDecryptionError(
            "Failed to decrypt vault: invalid master password or corrupted data"
        ) from exc


def _decode_b64_field(data: dict[str, object], field_name: str) -> bytes:
    raw_value = data.get(field_name)
    if not isinstance(raw_value, str) or not raw_value:
        raise VaultFormatError(f"Missing or invalid vault field: {field_name}")
    try:
        return base64.b64decode(raw_value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error) as exc:
        raise VaultFormatError(f"Invalid base64 encoding in vault field: {field_name}") from exc


def parse_vault_envelope(raw: bytes) -> VaultEnvelope:
    """Parse and validate serialized vault.enc bytes."""
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VaultFormatError("Invalid vault file format") from exc

    if not isinstance(parsed, dict):
        raise VaultFormatError("Invalid vault file structure")

    version = parsed.get("version")
    if isinstance(version, bool) or version != VAULT_FORMAT_VERSION:
        raise VaultFormatError("Unsupported vault format version")

    kdf_raw = parsed.get("kdf")
    if not isinstance(kdf_raw, dict):
        raise VaultFormatError("Missing or invalid KDF metadata")
    if kdf_raw.get("algorithm") != VAULT_KDF_ALGORITHM:
        raise VaultFormatError("Unsupported vault KDF algorithm")

    kdf_params = Argon2Params(
        memory_cost=kdf_raw.get("memory_cost"),
        time_cost=kdf_raw.get("time_cost"),
        parallelism=kdf_raw.get("parallelism"),
    )

    salt = _decode_b64_field(parsed, "salt")
    nonce = _decode_b64_field(parsed, "nonce")
    ciphertext = _decode_b64_field(parsed, "ciphertext")

    if len(salt) != VAULT_SALT_BYTES:
        raise VaultFormatError("Invalid vault salt length")
    if len(nonce) != VAULT_NONCE_BYTES:
        raise VaultFormatError("Invalid vault nonce length")
    if len(ciphertext) < AES_GCM_TAG_BYTES:
        raise VaultFormatError("Invalid vault ciphertext length")

    return VaultEnvelope(
        version=version,
        kdf_params=kdf_params,
        salt=salt,
        nonce=nonce,
        ciphertext=ciphertext,
    )


class KeyringBackend(Protocol):
    """Minimal protocol matching keyring module functions for dependency injection."""

    def get_password(self, service_name: str, username: str) -> str | None: ...
    def set_password(self, service_name: str, username: str, password: str) -> None: ...
    def delete_password(self, service_name: str, username: str) -> None: ...


class SecretStorage:
    """Stores access_token and application_key in the OS credential manager."""

    def __init__(
        self,
        service_name: str | None = None,
        backend: KeyringBackend | None = None,
    ) -> None:
        self._service_name = service_name or settings.keyring_service_name
        self._backend: KeyringBackend = backend or keyring

    @staticmethod
    def _token_key(profile: str) -> str:
        return f"{profile}:access_token"

    @staticmethod
    def _app_key_key() -> str:
        return "global:application_key"

    def get_access_token(self, profile: str = "default") -> str | None:
        value = self._backend.get_password(self._service_name, self._token_key(profile))
        return value.strip() if value and value.strip() else None

    def set_access_token(self, token: str, profile: str = "default") -> None:
        cleaned = token.strip()
        if not cleaned:
            raise ValueError("access_token cannot be empty")
        self._backend.set_password(self._service_name, self._token_key(profile), cleaned)

    def delete_access_token(self, profile: str = "default") -> None:
        try:
            self._backend.delete_password(self._service_name, self._token_key(profile))
        except PasswordDeleteError:
            pass

    def get_application_key(self) -> str | None:
        value = self._backend.get_password(self._service_name, self._app_key_key())
        return value.strip() if value and value.strip() else None

    def set_application_key(self, app_key: str) -> None:
        cleaned = app_key.strip()
        if not cleaned:
            raise ValueError("application_key cannot be empty")
        self._backend.set_password(self._service_name, self._app_key_key(), cleaned)

    @staticmethod
    def _credentials_key(profile: str) -> str:
        return f"{profile}:credentials"

    def get_credentials(self, profile: str = "default") -> tuple[str, str] | None:
        raw = self._backend.get_password(self._service_name, self._credentials_key(profile))
        if not raw or not raw.strip():
            return None
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        username = payload.get("username")
        password = payload.get("password")
        if (
            isinstance(username, str)
            and username.strip()
            and isinstance(password, str)
            and password
        ):
            return username.strip(), password
        return None

    def set_credentials(self, username: str, password: str, profile: str = "default") -> None:
        clean_user = username.strip()
        if not clean_user or not password:
            raise ValueError("username and password cannot be empty")
        serialized = json.dumps({"username": clean_user, "password": password}, separators=(",", ":"))
        self._backend.set_password(self._service_name, self._credentials_key(profile), serialized)

    def delete_credentials(self, profile: str = "default") -> None:
        try:
            self._backend.delete_password(self._service_name, self._credentials_key(profile))
        except PasswordDeleteError:
            pass
