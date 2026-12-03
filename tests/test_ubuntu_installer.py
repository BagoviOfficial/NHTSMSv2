from pathlib import Path
import subprocess


BASE_DIR = Path(__file__).resolve().parent.parent


def test_ubuntu_installer_has_valid_bash_syntax():
    installer = BASE_DIR / "scripts" / "installer"
    assert installer.is_file()
    result = subprocess.run(
        ["bash", "-n", str(installer)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_ubuntu_installer_uses_safe_first_boot_defaults():
    installer = (BASE_DIR / "scripts" / "installer").read_text(encoding="utf-8")
    assert "MPESA_ENVIRONMENT" in installer
    assert '"sandbox"' in installer
    assert "openssl rand -hex 32" in installer
    assert "seed_sacco_admin" in installer
    assert "createsuperuser" in installer


def test_production_sandbox_accepts_generated_installation_secrets(monkeypatch):
    from nht_sacco.config.settings import production

    monkeypatch.setattr(production, "MPESA_ENVIRONMENT", "sandbox")
    monkeypatch.setenv("SECRET_KEY", "s" * 64)
    monkeypatch.setenv("ALLOWED_HOSTS", "sacco.example.org,localhost")
    monkeypatch.setenv("DATABASE_URL", "postgresql://nht_user:strong-password@db:5432/nht_sms_db")
    monkeypatch.setenv("MPESA_CALLBACK_TOKEN", "c" * 64)
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "e" * 64)

    assert production.validate_production_secrets() is None


def test_production_live_mode_rejects_missing_daraja_credentials(monkeypatch):
    import pytest
    from django.core.exceptions import ImproperlyConfigured
    from nht_sacco.config.settings import production

    monkeypatch.setattr(production, "MPESA_ENVIRONMENT", "live")
    monkeypatch.setenv("SECRET_KEY", "s" * 64)
    monkeypatch.setenv("ALLOWED_HOSTS", "sacco.example.org,localhost")
    monkeypatch.setenv("DATABASE_URL", "postgresql://nht_user:strong-password@db:5432/nht_sms_db")
    monkeypatch.setenv("MPESA_CALLBACK_TOKEN", "c" * 64)
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "e" * 64)
    monkeypatch.delenv("MPESA_CONSUMER_KEY", raising=False)
    monkeypatch.delenv("MPESA_CONSUMER_SECRET", raising=False)
    monkeypatch.delenv("MPESA_PASSKEY", raising=False)

    with pytest.raises(ImproperlyConfigured, match="MPESA_CONSUMER_KEY"):
        production.validate_production_secrets()
