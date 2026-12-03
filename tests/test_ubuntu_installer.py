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
