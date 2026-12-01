from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from nht_sacco.apps.accounts.models import STAFF_ROLES, User, UserRole
from nht_sacco.apps.accounts.permissions import IsSystemAdmin
from nht_sacco.apps.audit.models import (
    AuditAction,
    AuditLog,
    AuditOutcome,
    SecurityIncidentCase,
    SecurityIncidentStatus,
)
from .serializers import SecurityIncidentCaseSerializer


class SecurityIncidentCaseViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Super Administrator-only security case management and response timeline."""
    queryset = (
        SecurityIncidentCase.objects
        .select_related('created_by', 'assigned_to')
        .prefetch_related('alerts', 'updates__author')
        .all()
    )
    serializer_class = SecurityIncidentCaseSerializer
    permission_classes = [IsSystemAdmin]
    filterset_fields = ['status', 'severity', 'priority']
    search_fields = ['case_reference', 'title', 'summary']
    ordering_fields = ['created_at', 'updated_at', 'priority', 'sla_due_at']

    def perform_create(self, serializer):
        case = serializer.save(created_by=self.request.user)
        AuditLog.log_action(
            actor=self.request.user,
            action=AuditAction.CREATE,
            entity_type='SECURITY_INCIDENT_CASE',
            entity_id=case.case_reference,
            outcome=AuditOutcome.SUCCESS,
            change_details={
                'alert_ids': [str(alert.pk) for alert in case.alerts.all()],
                'priority': case.priority,
                'severity': case.severity,
            },
        )

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        user_id = request.data.get('user_id')
        note = (request.data.get('note') or '').strip()
        if not user_id or not note:
            return Response(
                {'error': 'A staff user_id and assignment note are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            assignee = User.objects.get(pk=user_id, is_active=True)
        except User.DoesNotExist:
            return Response({'error': 'Active staff account not found.'}, status=status.HTTP_404_NOT_FOUND)
        if assignee.role not in STAFF_ROLES and not assignee.is_superuser:
            return Response({'error': 'Cases may only be assigned to staff accounts.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            case = SecurityIncidentCase.objects.select_for_update().get(pk=pk)
            case.assigned_to = assignee
            case.save(update_fields=['assigned_to', 'updated_at'])
            case.record_update(
                request.user,
                note,
                update_type='ASSIGNMENT',
            )
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None):
        new_status = request.data.get('status')
        note = (request.data.get('note') or '').strip()
        if new_status not in SecurityIncidentStatus.values:
            return Response({'error': 'A valid case status is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if not note:
            return Response({'error': 'A response note is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                case = SecurityIncidentCase.objects.select_for_update().get(pk=pk)
                case.record_update(request.user, note, new_status=new_status, update_type='STATUS')
        except ValidationError as exc:
            return Response({'error': exc.messages}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=['post'])
    def add_update(self, request, pk=None):
        note = (request.data.get('note') or '').strip()
        update_type = (request.data.get('update_type') or 'NOTE').strip().upper()
        if not note:
            return Response({'error': 'A case update note is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if update_type not in {'NOTE', 'CONTAINMENT', 'ROOT_CAUSE', 'RESOLUTION'}:
            return Response({'error': 'Unsupported update type.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            case = SecurityIncidentCase.objects.select_for_update().get(pk=pk)
            if update_type == 'CONTAINMENT':
                case.containment_notes = note
                case.save(update_fields=['containment_notes', 'updated_at'])
            elif update_type == 'ROOT_CAUSE':
                case.root_cause = note
                case.save(update_fields=['root_cause', 'updated_at'])
            elif update_type == 'RESOLUTION':
                case.resolution_summary = note
                case.save(update_fields=['resolution_summary', 'updated_at'])
            case.record_update(request.user, note, update_type=update_type)
        return Response(self.get_serializer(case).data)
