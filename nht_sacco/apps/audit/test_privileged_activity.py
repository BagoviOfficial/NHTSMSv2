from types import SimpleNamespace
from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from nht_sacco.apps.audit.middleware import PrivilegedActivityAuditMiddleware


class PrivilegedActivityAuditMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.staff = SimpleNamespace(
            is_authenticated=True,
            is_superuser=False,
            is_management_staff=True,
            role='ACCOUNTANT',
            username='finance.user',
        )

    @patch('nht_sacco.apps.audit.middleware.AuditLog.log_action')
    def test_staff_write_is_audited_without_request_body(self, audit):
        request = self.factory.post(
            '/api/v1/invoices/',
            data={'amount': '12345', 'secret': 'must-not-be-logged'},
            content_type='application/json',
            REMOTE_ADDR='192.0.2.10',
        )
        request.user = self.staff
        middleware = PrivilegedActivityAuditMiddleware(lambda req: HttpResponse(status=201))

        response = middleware(request)

        audit.assert_called_once()
        kwargs = audit.call_args.kwargs
        self.assertEqual(kwargs['actor'], self.staff)
        self.assertEqual(kwargs['entity_type'], 'PRIVILEGED_HTTP_ACTIVITY')
        self.assertEqual(kwargs['change_details']['method'], 'POST')
        self.assertEqual(kwargs['change_details']['path'], '/api/v1/invoices/')
        self.assertEqual(kwargs['change_details']['http_status'], 201)
        self.assertNotIn('secret', repr(kwargs['change_details']))
        self.assertTrue(response['X-Request-ID'])

    @patch('nht_sacco.apps.audit.middleware.AuditLog.log_action')
    def test_staff_sensitive_read_is_audited(self, audit):
        request = self.factory.get('/api/v1/users/?password=not-logged')
        request.user = self.staff
        middleware = PrivilegedActivityAuditMiddleware(lambda req: HttpResponse(status=200))

        middleware(request)

        audit.assert_called_once()
        details = audit.call_args.kwargs['change_details']
        self.assertEqual(details['path'], '/api/v1/users/')
        self.assertNotIn('password', repr(details))

    @patch('nht_sacco.apps.audit.middleware.AuditLog.log_action')
    def test_unauthorised_sensitive_route_is_recorded(self, audit):
        request = self.factory.get('/api/v1/settings/')
        request.user = SimpleNamespace(is_authenticated=False)
        middleware = PrivilegedActivityAuditMiddleware(lambda req: HttpResponse(status=403))

        middleware(request)

        audit.assert_called_once()
        self.assertEqual(audit.call_args.kwargs['outcome'], 'DENIED')
        self.assertIsNone(audit.call_args.kwargs['actor'])

    @patch('nht_sacco.apps.audit.middleware.AuditLog.log_action')
    def test_ordinary_public_read_is_not_audited(self, audit):
        request = self.factory.get('/health/')
        request.user = self.staff
        middleware = PrivilegedActivityAuditMiddleware(lambda req: HttpResponse(status=200))

        middleware(request)

        audit.assert_not_called()

    @patch('nht_sacco.apps.audit.middleware.AuditLog.log_action', side_effect=RuntimeError('audit store unavailable'))
    def test_audit_store_failure_does_not_replace_business_response(self, audit):
        request = self.factory.post('/api/v1/invoices/')
        request.user = self.staff
        middleware = PrivilegedActivityAuditMiddleware(lambda req: HttpResponse(status=201))

        response = middleware(request)

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response['X-Request-ID'])
