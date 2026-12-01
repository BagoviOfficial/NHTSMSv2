import logging
import threading
import time
import uuid

from django.http import HttpResponse

from .models import AuditAction, AuditLog, AuditOutcome

logger = logging.getLogger(__name__)

# Reads from these routes expose identity, authentication, configuration or audit data.
SENSITIVE_READ_PREFIXES = (
    '/admin',
    '/api/v1/users',
    '/api/v1/staff',
    '/api/v1/auth/mfa',
    '/api/v1/settings',
    '/api/v1/audit',
    '/accounts/',
)
WRITE_ACTIONS = {
    'POST': AuditAction.CREATE,
    'PUT': AuditAction.UPDATE,
    'PATCH': AuditAction.UPDATE,
    'DELETE': AuditAction.DELETE,
}


def _is_sensitive_read(path):
    return any(path == prefix or path.startswith(prefix.rstrip('/') + '/') for prefix in SENSITIVE_READ_PREFIXES)


def _is_staff_user(user):
    return bool(
        user
        and getattr(user, 'is_authenticated', False)
        and (
            getattr(user, 'is_superuser', False)
            or getattr(user, 'is_management_staff', False)
        )
    )


class AuditLogMiddleware:
    """
    Middleware that captures the current request in thread-local storage
    so model signals and domain services can attribute actions to the active user.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.request = request
        try:
            response = self.get_response(request)
        finally:
            _thread_locals.request = None
        return response


class PrivilegedActivityAuditMiddleware:
    """
    Records metadata for privileged writes and reads of sensitive administration
    endpoints. Request bodies, credentials, query strings and response bodies are
    deliberately excluded from the audit record.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = str(uuid.uuid4())
        started = time.monotonic()
        response = self.get_response(request)
        user = getattr(request, 'user', None)
        staff = _is_staff_user(user)
        method = request.method.upper()
        path = request.path
        sensitive_read = method in ('GET', 'HEAD') and _is_sensitive_read(path)
        privileged_write = staff and method in WRITE_ACTIONS
        denied_sensitive_access = (
            response.status_code in (401, 403)
            and _is_sensitive_read(path)
        )

        if privileged_write or (staff and sensitive_read) or denied_sensitive_access:
            action = WRITE_ACTIONS.get(method, AuditAction.VIEW if sensitive_read else AuditAction.SYSTEM)
            outcome = (
                AuditOutcome.DENIED if response.status_code in (401, 403)
                else AuditOutcome.FAILED if response.status_code >= 400
                else AuditOutcome.SUCCESS
            )
            try:
                AuditLog.log_action(
                    actor=user if getattr(user, 'is_authenticated', False) else None,
                    action=action,
                    entity_type='PRIVILEGED_HTTP_ACTIVITY',
                    entity_id=request_id,
                    outcome=outcome,
                    ip_address=request.META.get('REMOTE_ADDR'),
                    user_agent=request.META.get('HTTP_USER_AGENT', '')[:256],
                    change_details={
                        'request_id': request_id,
                        'method': method,
                        'path': path,
                        'http_status': response.status_code,
                        'actor_role': getattr(user, 'role', 'ANONYMOUS') if staff else 'ANONYMOUS',
                        'duration_ms': round((time.monotonic() - started) * 1000, 2),
                    },
                )
            except Exception:
                # Do not turn an otherwise completed business request into a 500,
                # but make audit-pipeline failures visible to operational logging.
                logger.exception('Failed to persist privileged activity audit event.')

        response['X-Request-ID'] = request_id
        return response


_thread_locals = threading.local()


def get_current_request():
    return getattr(_thread_locals, 'request', None)


def get_current_user():
    request = get_current_request()
    if request and hasattr(request, 'user') and request.user.is_authenticated:
        return request.user
    return None
