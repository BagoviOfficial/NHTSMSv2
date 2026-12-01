from django.contrib.auth.hashers import make_password
from django.test import TestCase
from rest_framework.test import APIClient

from django_otp.plugins.otp_totp.models import TOTPDevice
from nht_sacco.apps.accounts.models import MFARecoveryCode, User, UserRole


class MFARecoveryCodeAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='mfa-recovery-test',
            email='mfa-recovery@example.invalid',
            password='Strong-Test-Password-123!',
            role=UserRole.MEMBER,
        )
        TOTPDevice.objects.create(
            user=self.user,
            name='test-device',
            confirmed=True,
            key='12345678901234567890',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _set_pending_mfa(self):
        session = self.client.session
        session['mfa_pending_user_id'] = str(self.user.pk)
        session.save()

    def test_recovery_code_is_consumed_once(self):
        code = '0123456789ABCDEF01234567'
        MFARecoveryCode.objects.create(
            user=self.user,
            code_hash=make_password(code),
        )
        self._set_pending_mfa()

        first = self.client.post(
            '/api/v1/auth/mfa/recover/',
            {'code': code},
            format='json',
        )
        self.assertEqual(first.status_code, 200)
        recovery = MFARecoveryCode.objects.get(user=self.user)
        self.assertIsNotNone(recovery.used_at)

        session = self.client.session
        session['mfa_pending_user_id'] = str(self.user.pk)
        session.pop('mfa_verified_user_id', None)
        session.save()
        second = self.client.post(
            '/api/v1/auth/mfa/recover/',
            {'code': code},
            format='json',
        )
        self.assertEqual(second.status_code, 401)

    def test_recovery_code_issuance_requires_current_password_and_returns_ten_once(self):
        session = self.client.session
        session['mfa_verified_user_id'] = str(self.user.pk)
        session.pop('mfa_pending_user_id', None)
        session.save()

        denied = self.client.post(
            '/api/v1/auth/mfa/recovery-codes/',
            {'password': 'incorrect'},
            format='json',
        )
        self.assertEqual(denied.status_code, 403)

        issued = self.client.post(
            '/api/v1/auth/mfa/recovery-codes/',
            {'password': 'Strong-Test-Password-123!'},
            format='json',
        )
        self.assertEqual(issued.status_code, 201)
        self.assertEqual(len(issued.data['codes']), 10)
        self.assertTrue(all(len(item) == 24 for item in issued.data['codes']))
        self.assertEqual(MFARecoveryCode.objects.filter(user=self.user).count(), 10)
        self.assertTrue(all(len(row.code_hash) > 20 for row in MFARecoveryCode.objects.filter(user=self.user)))
        self.assertEqual(issued['Cache-Control'], 'private, no-store')
