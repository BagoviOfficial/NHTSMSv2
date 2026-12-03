# Ubuntu VPS Installer

The repository includes an interactive Ubuntu deployment script at scripts/installer.

## Supported platform
- Ubuntu Server 22.04 LTS or 24.04 LTS, amd64 or arm64.
- Root/sudo access, public IPv4, and inbound TCP 80/443.
- 4 GB RAM and 40 GB SSD recommended.

## Run
```bash
sudo apt-get update && sudo apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/BagoviOfficial/NHTSMSv2/main/scripts/installer -o installer
chmod 700 installer
sudo bash ./installer
```

Provide a DNS domain and email for Let's Encrypt. Without a domain, the installer uses a temporary self-signed certificate; browsers will warn that it is untrusted.

## First administrator
The installer offers to create the first Super Administrator interactively. Fresh installs enable the browser-based first-run wizard automatically. After signing in as the Super Administrator, open `https://your-domain/setup/` (or `https://server-ip/setup/`) to configure the SACCO profile and optional integrations. The wizard keeps M-Pesa in sandbox and locks itself after completion. If you skip administrator creation, run:
```bash
cd /opt/nht-sms
docker compose --env-file .env.production exec web python manage.py createsuperuser
```
Do not run seed_sacco_admin on production: that legacy command creates predefined sample staff accounts and predictable passwords.

## Safety and limitations
- Daraja starts in sandbox. Live payment processing requires SACCO authorisation and genuine live credentials.
- The installer preserves an existing .env.production and refuses to update a checkout with uncommitted changes.
- Docker named volumes hold persistent data. Never run docker compose down -v on a live installation.
- Back up PostgreSQL and private media and test restoration before production use.
- The browser wizard is enabled on fresh installs by `NHT_SETUP_REQUIRED=True`; existing installations remain unchanged unless an administrator explicitly enables it. The first administrator must sign in before using the wizard.
- Container health is not a substitute for SACCO acceptance testing, payment verification or a tested restore.