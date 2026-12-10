import base64
import json
import logging
import os
from pathlib import Path

import pytest

from storage.secrets import (
    Argon2Params,
    VaultDecryptionError,
    VaultFormatError,
    VaultLockedError,
)
from storage.vault import EncryptedCredentialsVault

FAST_KDF = Argon2Params(memory_cost=8192, time_cost=1, parallelism=1)


def _read_vault_json(vault_path: Path) -> dict:
    return json.loads(vault_path.read_text(encoding="utf-8"))


def _write_vault_json(vault_path: Path, data: dict) -> None:
    vault_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def test_vault_create_lock_unlock_save_load_lifecycle(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.enc"
    vault = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)

    assert not vault.exists
    assert not vault.is_unlocked

    vault.create("correct-horse-battery-staple", "alice_student", "S3cretPass!1")
    assert vault.exists
    assert vault.is_unlocked
    assert vault.load() == ("alice_student", "S3cretPass!1")

    raw_text = vault_path.read_text(encoding="utf-8")
    assert "alice_student" not in raw_text
    assert "S3cretPass!1" not in raw_text
    assert "correct-horse-battery-staple" not in raw_text

    envelope = _read_vault_json(vault_path)
    assert set(envelope.keys()) == {"version", "kdf", "salt", "nonce", "ciphertext"}
    assert envelope["version"] == 1
    assert envelope["kdf"] == {
        "algorithm": "argon2id",
        "memory_cost": 8192,
        "time_cost": 1,
        "parallelism": 1,
    }
    first_nonce = envelope["nonce"]

    vault.lock()
    assert not vault.is_unlocked
    with pytest.raises(VaultLockedError):
        vault.load()
    with pytest.raises(VaultLockedError):
        vault.save("bob", "NewPass!2")

    reopened = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)
    reopened.unlock("correct-horse-battery-staple")
    assert reopened.is_unlocked
    assert reopened.load() == ("alice_student", "S3cretPass!1")

    reopened.save("bob_student", "UpdatedPass!2")
    assert reopened.load() == ("bob_student", "UpdatedPass!2")

    updated_envelope = _read_vault_json(vault_path)
    assert updated_envelope["nonce"] != first_nonce

    reopened.lock()
    reopened.unlock("correct-horse-battery-staple")
    assert reopened.load() == ("bob_student", "UpdatedPass!2")


def test_vault_wrong_master_password_raises_decryption_error(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.enc"
    vault = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)
    vault.create("my-real-master-passphrase", "student1", "pass1")
    vault.lock()

    with pytest.raises(VaultDecryptionError):
        vault.unlock("wrong-master-passphrase")
    assert not vault.is_unlocked


def test_vault_corrupted_ciphertext_or_auth_tag_mismatch(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.enc"
    vault = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)
    vault.create("master-passphrase-123", "student1", "pass1")
    vault.lock()

    data = _read_vault_json(vault_path)
    ct_bytes = bytearray(base64.b64decode(data["ciphertext"]))
    ct_bytes[-1] ^= 0xFF
    data["ciphertext"] = base64.b64encode(bytes(ct_bytes)).decode("ascii")
    _write_vault_json(vault_path, data)

    with pytest.raises(VaultDecryptionError):
        vault.unlock("master-passphrase-123")


def test_vault_tampered_version_and_kdf_params(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.enc"
    vault = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)
    vault.create("master-passphrase-123", "student1", "pass1")
    vault.lock()
    baseline = _read_vault_json(vault_path)

    for bad_version in (2, 0, "1", True):
        tampered = dict(baseline)
        tampered["version"] = bad_version
        _write_vault_json(vault_path, tampered)
        with pytest.raises(VaultFormatError):
            vault.unlock("master-passphrase-123")

    tampered_algo = json.loads(json.dumps(baseline))
    tampered_algo["kdf"]["algorithm"] = "pbkdf2"
    _write_vault_json(vault_path, tampered_algo)
    with pytest.raises(VaultFormatError):
        vault.unlock("master-passphrase-123")

    for bad_mem in (0, -1, 1024, 999_999_999, True, "8192"):
        tampered_mem = json.loads(json.dumps(baseline))
        tampered_mem["kdf"]["memory_cost"] = bad_mem
        _write_vault_json(vault_path, tampered_mem)
        with pytest.raises(VaultFormatError):
            vault.unlock("master-passphrase-123")

    # Even in-bounds tampering of KDF params must fail GCM AAD verification.
    tampered_in_bounds = json.loads(json.dumps(baseline))
    tampered_in_bounds["kdf"]["memory_cost"] = 16384
    _write_vault_json(vault_path, tampered_in_bounds)
    with pytest.raises(VaultDecryptionError):
        vault.unlock("master-passphrase-123")


def test_vault_atomic_write_preserves_existing_file_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault_path = tmp_path / "vault.enc"
    vault = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)
    vault.create("master-passphrase-123", "original_user", "original_pass")
    original_bytes = vault_path.read_bytes()

    def failing_replace(src: Path, dst: Path) -> None:
        raise OSError("simulated disk failure")

    monkeypatch.setattr(os, "replace", failing_replace)

    with pytest.raises(OSError, match="simulated disk failure"):
        vault.save("new_user", "new_pass")

    assert vault_path.read_bytes() == original_bytes
    leftover_tmps = [p for p in tmp_path.iterdir() if p.name != "vault.enc"]
    assert leftover_tmps == []

    monkeypatch.undo()
    vault.lock()
    vault.unlock("master-passphrase-123")
    assert vault.load() == ("original_user", "original_pass")


def test_vault_logs_and_exceptions_never_leak_secrets(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    master = "MasterSecret!987"
    wrong_master = "WrongMaster!654"
    username = "secret_user_login"
    password = "UserSecret!321"

    vault_path = tmp_path / "vault.enc"
    vault = EncryptedCredentialsVault(vault_path, kdf_params=FAST_KDF)

    with caplog.at_level(logging.DEBUG):
        vault.create(master, username, password)
        vault.save(username, password)
        vault.lock()

        with pytest.raises(VaultLockedError) as locked_exc:
            vault.load()

        with pytest.raises(VaultDecryptionError) as decrypt_exc:
            vault.unlock(wrong_master)

        vault.unlock(master)
        assert vault.load() == (username, password)

    combined_output = "\n".join(
        [
            caplog.text,
            str(locked_exc.value),
            str(decrypt_exc.value),
        ]
    )
    for sensitive in (master, wrong_master, username, password):
        assert sensitive not in combined_output
