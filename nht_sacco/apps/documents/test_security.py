from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.http import Http404
from django.test import RequestFactory, SimpleTestCase

from nht_sacco.apps.accounts.models import UserRole
from nht_sacco.apps.documents.views import DocumentDownloadView
from nht_sacco.apps.audit.models import AuditOutcome


class DocumentDownloadAuthorisationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.document_id = uuid4()
        self.document = SimpleNamespace(
            pk=self.document_id,
            vehicle=None,
            member=None,
            driver=None,
        )
        self.member_without_document_ownership = SimpleNamespace(
            is_authenticated=True,
            is_superuser=False,
            role=UserRole.MEMBER,
        )

    @patch('nht_sacco.apps.documents.views.AuditLog.objects.create')
    @patch('nht_sacco.apps.documents.views.get_object_or_404')
    def test_unrelated_member_cannot_download_document(self, get_document, create_audit_log):
        get_document.return_value = self.document
        request = self.factory.get(f'/documents/{self.document_id}/download/')
        request.user = self.member_without_document_ownership

        with self.assertRaises(Http404):
            DocumentDownloadView.as_view()(request, pk=self.document_id)

        create_audit_log.assert_called_once()
        self.assertEqual(
            create_audit_log.call_args.kwargs['outcome'],
            AuditOutcome.DENIED,
        )

    @patch('nht_sacco.apps.documents.views.AuditLog.objects.create')
    @patch('nht_sacco.apps.documents.views.get_object_or_404')
    def test_denied_response_does_not_disclose_document_identifier(self, get_document, _create_audit_log):
        get_document.return_value = self.document
        request = self.factory.get(f'/documents/{self.document_id}/download/')
        request.user = self.member_without_document_ownership

        with self.assertRaises(Http404) as raised:
            DocumentDownloadView.as_view()(request, pk=self.document_id)

        self.assertNotIn(str(self.document_id), str(raised.exception))
