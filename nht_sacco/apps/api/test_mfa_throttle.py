from types import SimpleNamespace

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from nht_sacco.apps.api.views_auth import (
    MFA_MAX_ATTEMPTS,
    _clear_mfa_failures,
    _mfa_attempt_cache_key,
    _mfa_is_throttled,
    _record_mfa_failure,
)


@override_settings(
    CACHES={
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'nht-mfa-throttle-tests',
        }
    }
)
class MfaAttemptThrottleTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.user = SimpleNamespace(pk='user-123')
        self.request = SimpleNamespace(
            session=SimpleNamespace(session_key='session-abc')
        )

    def tearDown(self):
        cache.clear()

    def test_throttle_activates_at_configured_attempt_limit(self):
        for attempt in range(MFA_MAX_ATTEMPTS - 1):
            self.assertEqual(
                _record_mfa_failure(self.user, self.request, 'verify'),
                attempt + 1,
            )
            self.assertFalse(_mfa_is_throttled(self.user, self.request, 'verify'))

        _record_mfa_failure(self.user, self.request, 'verify')
        self.assertTrue(_mfa_is_throttled(self.user, self.request, 'verify'))

    def test_attempts_are_shared_across_sessions_but_separate_by_purpose(self):
        _record_mfa_failure(self.user, self.request, 'verify')
        other_session = SimpleNamespace(
            session=SimpleNamespace(session_key='different-session')
        )
        self.assertEqual(
            cache.get(_mfa_attempt_cache_key(self.user, other_session, 'verify')),
            1,
        )
        self.assertFalse(_mfa_is_throttled(self.user, self.request, 'enrol'))

    def test_success_reset_clears_only_matching_scope(self):
        _record_mfa_failure(self.user, self.request, 'verify')
        _record_mfa_failure(self.user, self.request, 'enrol')
        _clear_mfa_failures(self.user, self.request, 'verify')
        self.assertFalse(_mfa_is_throttled(self.user, self.request, 'verify'))
        self.assertEqual(
            cache.get(_mfa_attempt_cache_key(self.user, self.request, 'enrol')),
            1,
        )
