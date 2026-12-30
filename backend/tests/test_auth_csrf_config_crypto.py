import logging

import pytest

from app.auth import config, crypto, csrf, redaction

ORIGINS = ["http://localhost:3000"]
OK = {"Origin": "http://localhost:3000", "X-Requested-With": "CodeScout"}


def test_safe_methods_skip_csrf():
    csrf.check_csrf("GET", {}, ORIGINS)


def test_csrf_accepts_valid():
    csrf.check_csrf("POST", OK, ORIGINS)


def test_csrf_rejects_bad_origin():
    with pytest.raises(csrf.CsrfError):
        csrf.check_csrf("POST", {**OK, "Origin": "https://evil.example"}, ORIGINS)


def test_csrf_rejects_missing_custom_header():
    with pytest.raises(csrf.CsrfError):
        csrf.check_csrf("DELETE", {"Origin": "http://localhost:3000"}, ORIGINS)


def test_csrf_rejects_missing_origin_and_referer():
    with pytest.raises(csrf.CsrfError):
        csrf.check_csrf("POST", {"X-Requested-With": "CodeScout"}, ORIGINS)


def test_csrf_referer_fallback():
    h = {"Referer": "http://localhost:3000/page", "X-Requested-With": "CodeScout"}
    csrf.check_csrf("POST", h, ORIGINS)
    h["Referer"] = "http://localhost:3000.evil.example/page"
    with pytest.raises(csrf.CsrfError):
        csrf.check_csrf("POST", h, ORIGINS)


def test_dev_mode_guard():
    with pytest.raises(config.AuthConfigError):
        config.load_config({"AUTH_DISABLED": "true"})
    with pytest.raises(config.AuthConfigError):
        config.load_config({"AUTH_DISABLED": "true", "APP_ENV": "production"})
    assert config.load_config({"AUTH_DISABLED": "true", "APP_ENV": "development"}).auth_disabled
    assert not config.load_config({}).auth_disabled


def test_wildcard_origin_rejected_and_secure_default():
    with pytest.raises(config.AuthConfigError):
        config.load_config({"CORS_ALLOWED_ORIGINS": "*"})
    assert config.load_config({}).cookie_secure is True
    assert config.load_config({"COOKIE_SECURE": "false"}).cookie_secure is False


def test_config_repr_hides_secrets():
    cfg = config.load_config({"GITHUB_OAUTH_CLIENT_SECRET": "supersecretvalue"})
    assert "supersecretvalue" not in repr(cfg)


class FakeCipher:
    """Test double: reversible, but output never contains the plaintext."""

    def encrypt(self, p):
        return "enc:" + p[::-1]

    def decrypt(self, c):
        return c[4:][::-1]


def test_cipher_interface_stored_value_not_plaintext():
    c = FakeCipher()
    assert "gho_secret" not in c.encrypt("gho_secret")
    assert c.decrypt(c.encrypt("gho_secret")) == "gho_secret"


def test_null_cipher_fails_closed():
    with pytest.raises(crypto.CipherError):
        crypto.NullCipher().encrypt("x")
    with pytest.raises(crypto.CipherError):
        crypto.NullCipher().decrypt("x")
    assert isinstance(crypto.build_cipher(""), crypto.NullCipher)


def test_fernet_requires_key_and_library_fails_closed():
    with pytest.raises(crypto.CipherError):
        crypto.FernetCipher("")
    try:
        import cryptography  # noqa: F401
    except ImportError:
        with pytest.raises(crypto.CipherError):
            crypto.FernetCipher("a" * 44)


@pytest.mark.parametrize(
    "text",
    [
        "token ghp_" + "A" * 36,
        "github_pat_" + "B" * 30,
        "access_token=gho_" + "C" * 30,
        '{"access_token": "abcdefghijklmnop"}',
        "Authorization: Bearer abcdefghijklmnopqrstuv",
        "cookie codescout_session=abc123def456",
        "client_secret=hunter2hunter2",
    ],
)
def test_mask_secrets(text):
    out = redaction.mask_secrets(text)
    assert "[REDACTED]" in out
    for frag in ("ghp_AAAA", "github_pat_BBBB", "gho_CCCC", "abcdefghijklmnop", "abc123def456", "hunter2"):
        assert frag not in out


def test_log_record_factory_redacts(caplog):
    redaction.install_log_redaction()
    redaction.install_log_redaction()  # idempotent
    logger = logging.getLogger("codescout.test")
    with caplog.at_level(logging.INFO, logger="codescout.test"):
        logger.info("got %s", "ghp_" + "Z" * 30)
    assert "ghp_ZZZZ" not in caplog.text
    assert "[REDACTED]" in caplog.text
