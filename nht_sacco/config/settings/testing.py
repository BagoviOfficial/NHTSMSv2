"""
Testing settings for NHT-SMS.
"""

import os
from .base import *

DEBUG = False
TESTING = True

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Use PostgreSQL in CI when TEST_DATABASE_URL is supplied; retain fast in-memory
# SQLite for local unit tests where no external database is configured.
TEST_DATABASE_URL = os.getenv('TEST_DATABASE_URL', '').strip()
if TEST_DATABASE_URL:
    DATABASES = {'default': env.db_url_config(TEST_DATABASE_URL)}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': ':memory:',
        }
    }

# In-memory email mailer
MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
    }
}

# Disable rate limiting during automated test suites
AXES_ENABLED = False

# Dedicated testing encryption key
SETTINGS_ENCRYPTION_KEY = 'test-settings-encryption-key-for-nht-sms-automated-testing-32chars'
SETTINGS_ENCRYPTION_KEY_FILE = None
SETTINGS_ENCRYPTION_KEY_FALLBACKS = []
OTP_TOTP_THROTTLE_FACTOR = 0
