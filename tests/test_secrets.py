import pytest
from keyring.errors import PasswordDeleteError

from storage.secrets import SecretStorage


class InMemoryKeyring:
    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service_name: str, username: str) -> str | None:
        return self.store.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self.store[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        if (service_name, username) not in self.store:
            raise PasswordDeleteError("not found")
        del self.store[(service_name, username)]


def test_secret_storage_saves_reads_and_deletes_token():
    secrets = SecretStorage(service_name="TestJournal", backend=InMemoryKeyring())
    assert secrets.get_access_token() is None

    secrets.set_access_token("  jwt-token-123  ")
    assert secrets.get_access_token() == "jwt-token-123"

    secrets.delete_access_token()
    assert secrets.get_access_token() is None
    # Deleting missing token should be idempotent.
    secrets.delete_access_token()


def test_secret_storage_rejects_empty_values():
    secrets = SecretStorage(service_name="TestJournal", backend=InMemoryKeyring())
    with pytest.raises(ValueError):
        secrets.set_access_token("   ")
    with pytest.raises(ValueError):
        secrets.set_application_key("")
    with pytest.raises(ValueError):
        secrets.set_credentials("  ", "pass")


def test_secret_storage_saves_reads_and_deletes_credentials():
    secrets = SecretStorage(service_name="TestJournal", backend=InMemoryKeyring())
    assert secrets.get_credentials() is None

    secrets.set_credentials("  student1  ", "p@ss!")
    assert secrets.get_credentials() == ("student1", "p@ss!")

    secrets.delete_credentials()
    assert secrets.get_credentials() is None
    secrets.delete_credentials()
