"""Token encryption at rest.

No cryptography is implemented here. FernetCipher wraps the `cryptography`
package (imported lazily). Anything unavailable or misconfigured fails closed.
"""

from typing import Protocol


class CipherError(RuntimeError):
    pass


class TokenCipher(Protocol):
    def encrypt(self, plaintext: str) -> str: ...

    def decrypt(self, ciphertext: str) -> str: ...


class NullCipher:
    """Fails closed: tokens are never stored without real encryption."""

    def encrypt(self, plaintext: str) -> str:
        raise CipherError("token encryption is not configured; refusing to store token")

    def decrypt(self, ciphertext: str) -> str:
        raise CipherError("token encryption is not configured")


class FernetCipher:
    def __init__(self, key: str):
        if not key:
            raise CipherError("TOKEN_ENCRYPTION_KEY is not set")
        try:
            from cryptography.fernet import Fernet
        except ImportError as exc:
            raise CipherError("the 'cryptography' package is required") from exc
        try:
            self._fernet = Fernet(key.encode("ascii"))
        except Exception as exc:
            raise CipherError("TOKEN_ENCRYPTION_KEY is invalid") from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except Exception as exc:
            raise CipherError("token could not be decrypted") from exc


def build_cipher(key: str) -> TokenCipher:
    """FernetCipher when a key is set, otherwise NullCipher (fail closed)."""
    return FernetCipher(key) if key else NullCipher()
