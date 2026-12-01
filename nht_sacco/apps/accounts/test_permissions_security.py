"""Regression tests for the central role and object-scope permission helpers."""

from types import SimpleNamespace
from unittest import TestCase

from nht_sacco.apps.accounts.models import STAFF_ROLES, UserRole
from nht_sacco.apps.accounts.permissions import (
    IsAuditorReadOnly,
    IsFinanceStaff,
    IsMemberUser,
    IsRegistryOrOpsStaff,
    IsSystemAdmin,
    has_any_role,
    role_permission_factory,
    scope_queryset_for_member,
)


def user(role=None, *, authenticated=True, superuser=False, **attrs):
    return SimpleNamespace(
        is_authenticated=authenticated,
        is_superuser=superuser,
        role=role,
        **attrs,
    )


def request_for(actor, method="GET"):
    return SimpleNamespace(user=actor, method=method)


class RolePermissionRegressionTests(TestCase):
    def test_anonymous_user_is_denied_by_role_helpers(self):
        actor = user(UserRole.SUPER_ADMIN, authenticated=False)
        self.assertFalse(has_any_role(actor, {UserRole.SUPER_ADMIN}))
        self.assertFalse(IsSystemAdmin().has_permission(request_for(actor), None))

    def test_super_admin_role_and_django_superuser_both_receive_admin_access(self):
        role_admin = user(UserRole.SUPER_ADMIN)
        django_admin = user(UserRole.MEMBER, superuser=True)

        self.assertTrue(IsSystemAdmin().has_permission(request_for(role_admin), None))
        self.assertTrue(IsSystemAdmin().has_permission(request_for(django_admin), None))

    def test_member_cannot_receive_registry_or_finance_staff_access(self):
        actor = user(UserRole.MEMBER)

        self.assertFalse(IsRegistryOrOpsStaff().has_permission(request_for(actor), None))
        self.assertFalse(IsFinanceStaff().has_permission(request_for(actor), None))

    def test_each_declared_staff_role_is_recognised_as_management(self):
        for role in STAFF_ROLES:
            with self.subTest(role=role):
                self.assertTrue(has_any_role(user(role), set(STAFF_ROLES)))

    def test_auditor_is_read_only(self):
        actor = user(UserRole.AUDITOR)

        for method in ("GET", "HEAD", "OPTIONS"):
            with self.subTest(method=method):
                self.assertTrue(IsAuditorReadOnly().has_permission(request_for(actor, method), None))

        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                self.assertFalse(IsAuditorReadOnly().has_permission(request_for(actor, method), None))

    def test_role_factory_can_grant_auditor_read_without_write(self):
        permission = role_permission_factory({UserRole.ACCOUNTANT}, allow_auditor_read=True)()
        auditor = user(UserRole.AUDITOR)
        accountant = user(UserRole.ACCOUNTANT)

        self.assertTrue(permission.has_permission(request_for(auditor, "GET"), None))
        self.assertFalse(permission.has_permission(request_for(auditor, "POST"), None))
        self.assertTrue(permission.has_permission(request_for(accountant, "POST"), None))

    def test_member_permission_accepts_member_role_or_linked_profile(self):
        role_member = user(UserRole.MEMBER)
        linked_profile = user(UserRole.FIELD_OFFICER, member_profile=object())
        unrelated_staff = user(UserRole.FIELD_OFFICER)

        permission = IsMemberUser()
        self.assertTrue(permission.has_permission(request_for(role_member), None))
        self.assertTrue(permission.has_permission(request_for(linked_profile), None))
        self.assertFalse(permission.has_permission(request_for(unrelated_staff), None))


class QuerySetScopeRegressionTests(TestCase):
    class FakeQuerySet:
        def __init__(self):
            self.filtered = None
            self.was_emptied = False

        def filter(self, *args, **kwargs):
            self.filtered = (args, kwargs)
            return self

        def none(self):
            self.was_emptied = True
            return self

    def test_member_queryset_is_scoped_to_linked_member(self):
        member = object()
        queryset = self.FakeQuerySet()
        actor = user(UserRole.MEMBER, member_profile=member)

        result = scope_queryset_for_member(queryset, actor)

        self.assertIs(result, queryset)
        self.assertEqual(queryset.filtered, ((), {"member": member}))

    def test_unlinked_member_receives_empty_queryset(self):
        queryset = self.FakeQuerySet()
        actor = user(UserRole.MEMBER)

        result = scope_queryset_for_member(queryset, actor)

        self.assertIs(result, queryset)
        self.assertTrue(queryset.was_emptied)

    def test_custom_scope_builder_is_applied_to_member_queryset(self):
        member = object()
        predicate = object()
        queryset = self.FakeQuerySet()
        actor = user(UserRole.MEMBER, member_profile=member)

        result = scope_queryset_for_member(
            queryset,
            actor,
            q_builder=lambda linked_member: predicate if linked_member is member else None,
        )

        self.assertIs(result, queryset)
        self.assertEqual(queryset.filtered, ((predicate,), {}))

    def test_non_member_queryset_is_not_restricted_by_member_helper(self):
        queryset = self.FakeQuerySet()
        actor = user(UserRole.ACCOUNTANT)

        result = scope_queryset_for_member(queryset, actor)

        self.assertIs(result, queryset)
        self.assertIsNone(queryset.filtered)
        self.assertFalse(queryset.was_emptied)
