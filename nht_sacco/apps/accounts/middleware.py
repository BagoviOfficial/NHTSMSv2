import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse


class SessionSecurityMiddleware:
    """
    Enforce idle expiry, forced password changes and TOTP completion.

    TOTP remains opt-in for accounts without a confirmed device. Once a user
    has a confirmed device, every authenticated session must complete a fresh
    challenge. The verification marker is bound to the authenticated user ID.
    """

    MFA_ALLOWED_PATHS = {
        "/api/v1/auth/me/",
        "/api/v1/auth/mfa/verify/",
        "/api/v1/auth/mfa/recover/",
        "/api/v1/auth/logout/",
        "/accounts/totp/verify/",
    }
    SPA_SHELL_PATHS = {"/app/", "/admin/"}

    def __init__(self, get_response):
        self.get_response = get_response

    def _mfa_required(self, request):
        user_id = str(request.user.pk)
        if request.session.get("mfa_verified_user_id") == user_id:
            return False

        # Import lazily so middleware initialisation does not load app models.
        from django_otp.plugins.otp_totp.models import TOTPDevice

        if not TOTPDevice.objects.filter(user_id=request.user.pk, confirmed=True).exists():
            request.session.pop("mfa_pending_user_id", None)
            return False

        request.session["mfa_pending_user_id"] = user_id
        return True

    def _mfa_challenge_response(self, request):
        if request.path.startswith("/api/"):
            return JsonResponse(
                {
                    "error": "Multi-factor authentication is required.",
                    "mfa_required": True,
                },
                status=403,
            )
        return redirect("/app/#mfa-challenge")

    def __call__(self, request):
        if request.user.is_authenticated:
            if self._mfa_required(request):
                static_url = getattr(settings, "STATIC_URL", "/static/")
                media_url = getattr(settings, "MEDIA_URL", "/media/")
                allowed = (
                    request.path in self.MFA_ALLOWED_PATHS
                    or request.path in self.SPA_SHELL_PATHS
                    or request.path.startswith(static_url)
                    or request.path.startswith(media_url)
                )
                if not allowed:
                    return self._mfa_challenge_response(request)

            now = time.time()
            last_activity = request.session.get("last_activity")
            is_staff = request.user.is_staff or getattr(
                request.user, "is_management_staff", False
            )
            timeout = (
                getattr(settings, "SESSION_IDLE_TIMEOUT_STAFF_SECONDS", 1800)
                if is_staff
                else getattr(settings, "SESSION_IDLE_TIMEOUT_MEMBER_SECONDS", 43200)
            )

            if last_activity and (now - last_activity) > timeout:
                logout(request)
                messages.warning(
                    request,
                    "Your session has expired due to inactivity. Please log in again.",
                )
                return redirect("accounts:login")

            request.session["last_activity"] = now

            if getattr(request.user, "must_change_password", False):
                try:
                    pw_change_url = reverse("accounts:password_change")
                    logout_url = reverse("accounts:logout")
                except Exception:
                    pw_change_url = "/accounts/password-change/"
                    logout_url = "/accounts/logout/"

                static_url = getattr(settings, "STATIC_URL", "/static/")
                media_url = getattr(settings, "MEDIA_URL", "/media/")
                path = request.path
                allowed = (
                    path.startswith(pw_change_url)
                    or path.startswith(logout_url)
                    or path.startswith("/api/v1/auth/password-change/")
                    or path.startswith("/api/v1/auth/logout/")
                    or path.startswith("/api/v1/auth/me/")
                    or path.startswith(static_url)
                    or path.startswith(media_url)
                )
                if not allowed:
                    messages.warning(
                        request,
                        "Security Policy: You must change your password before continuing.",
                    )
                    return redirect("accounts:password_change")

        return self.get_response(request)
