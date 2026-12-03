import pytest
from rest_framework.test import APIClient
from django.test import override_settings

from nht_sacco.apps.accounts.models import User, UserRole
from nht_sacco.apps.integrations.crypto import CryptoService
from nht_sacco.apps.integrations.models import (
    CompanyProfile,
    InstallationState,
    SystemConfiguration,
)
from nht_sacco.apps.integrations.services import ConfigurationService


@pytest.fixture
def setup_admin(db):
    return User.objects.create_superuser(
        username='first_run_admin',
        email='first-run-admin@example.test',
        password='StrongSetupPassword123!',
        role=UserRole.SUPER_ADMIN,
    )


@pytest.mark.django_db
def test_setup_endpoints_require_superadmin():
    client = APIClient()
    assert client.get('/settings/api/v1/setup/status/').status_code in (401, 403)

    member = User.objects.create_user(
        username='setup_member',
        email='setup-member@example.test',
        password='StrongSetupPassword123!',
        role=UserRole.MEMBER,
    )
    client.force_authenticate(member)
    assert client.get('/settings/api/v1/setup/status/').status_code == 403


@pytest.mark.django_db
@override_settings(NHT_SETUP_REQUIRED=True)
def test_setup_status_is_enabled_until_completed(setup_admin):
    client = APIClient()
    client.force_authenticate(setup_admin)

    response = client.get('/settings/api/v1/setup/status/')
    assert response.status_code == 200
    assert response.data['enabled'] is True
    assert response.data['setup_required'] is True

    InstallationState.objects.filter(key='default').update(is_complete=True)
    response = client.get('/settings/api/v1/setup/status/')
    assert response.data['completed'] is True
    assert response.data['setup_required'] is False


@pytest.mark.django_db
@override_settings(NHT_SETUP_REQUIRED=True)
def test_setup_integrations_encrypt_secrets_and_never_return_them(setup_admin):
    client = APIClient()
    client.force_authenticate(setup_admin)
    secret = 'one-time-daraja-secret-value'
    response = client.post(
        '/settings/api/v1/setup/integrations/',
        {
            'daraja': {
                'consumer_secret': secret,
                'business_shortcode': '654321',
            },
        },
        format='json',
    )
    assert response.status_code == 200
    assert secret not in str(response.data)

    stored = SystemConfiguration.objects.get(key='mpesa.consumer_secret')
    assert stored.raw_value.startswith(CryptoService.CIPHER_PREFIX)
    assert secret not in stored.raw_value
    assert ConfigurationService.get_secret('mpesa.consumer_secret') == secret
    assert ConfigurationService.get_str('mpesa.environment') == 'sandbox'


@pytest.mark.django_db
@override_settings(NHT_SETUP_REQUIRED=True)
def test_complete_setup_requires_https_and_rotates_factory_callback_token(setup_admin):
    profile = CompanyProfile.get_active()
    profile.physical_address = 'Mandera Town, Mandera County, Kenya'
    profile.official_email = 'operations@example.test'
    profile.phone_numbers = '+254712345678'
    profile.updated_by = setup_admin
    profile.save()
    client = APIClient()
    client.force_authenticate(setup_admin)

    insecure = client.post('/settings/api/v1/setup/complete/', {}, format='json')
    assert insecure.status_code == 400
    assert InstallationState.objects.filter(key='default', is_complete=True).exists() is False

    secure = client.post('/settings/api/v1/setup/complete/', {}, format='json', secure=True)
    assert secure.status_code == 200
    assert secure.data['completed'] is True
    state = InstallationState.objects.get(key='default')
    assert state.is_complete is True
    assert state.completed_by == setup_admin

    callback = SystemConfiguration.objects.get(key='mpesa.callback_url')
    assert callback.raw_value.startswith('https://testserver/api/v1/payments/mpesa/callback/')
    callback_token = ConfigurationService.get_secret('mpesa.callback_token')
    assert callback_token
    assert callback_token != 'nht-mpesa-token-secret'
    assert len(callback_token) >= 40

    repeat = client.post('/settings/api/v1/setup/complete/', {}, format='json', secure=True)
    assert repeat.status_code == 200
    assert repeat.data['completed'] is True


@pytest.mark.django_db
@override_settings(NHT_SETUP_REQUIRED=True)
def test_setup_rejects_weak_callback_token_before_completion(setup_admin):
    client = APIClient()
    client.force_authenticate(setup_admin)
    response = client.post(
        '/settings/api/v1/setup/integrations/',
        {'daraja': {'callback_token': 'weak-token'}},
        format='json',
    )
    assert response.status_code == 400
    assert 'at least 32 characters' in response.data['error']


@pytest.mark.django_db
@override_settings(NHT_SETUP_REQUIRED=True)
def test_setup_integration_writes_are_locked_after_completion(setup_admin):
    InstallationState.objects.filter(key='default').update(is_complete=True)
    client = APIClient()
    client.force_authenticate(setup_admin)
    response = client.post(
        '/settings/api/v1/setup/integrations/',
        {'sms': {'username': 'should-not-save'}},
        format='json',
    )
    assert response.status_code == 409
