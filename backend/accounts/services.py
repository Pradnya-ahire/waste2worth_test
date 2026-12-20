"""
Approval business logic, kept in ONE place.

Today the Django admin site calls these (see admin.py). Later, the Hub module (M3)
and Admin module (M5) screens should call the same functions instead of copying
the logic:

    approve_hub / reject_hub                          -> Admin approves hub registrations
    approve_collector_request / reject_collector_request -> Hub approves collectors
"""
from django.db import transaction
from django.utils import timezone

from .models import AdminProfile, CollectionHub, HubCollector, User


@transaction.atomic
def approve_hub(hub, admin_user):
    hub.approval_status = CollectionHub.ApprovalStatus.APPROVED
    if admin_user is not None and admin_user.role == User.Role.ADMIN:
        hub.approved_by_admin, _ = AdminProfile.objects.get_or_create(user=admin_user)
    hub.save()
    hub.user.account_status = User.AccountStatus.APPROVED
    hub.user.save(update_fields=['account_status'])


@transaction.atomic
def reject_hub(hub):
    hub.approval_status = CollectionHub.ApprovalStatus.REJECTED
    hub.save()
    hub.user.account_status = User.AccountStatus.REJECTED
    hub.user.save(update_fields=['account_status'])


@transaction.atomic
def approve_collector_request(association):
    association.association_status = HubCollector.AssociationStatus.APPROVED
    association.responded_at = timezone.now()
    association.save()
    user = association.collector.user
    user.account_status = User.AccountStatus.APPROVED
    user.save(update_fields=['account_status'])


@transaction.atomic
def reject_collector_request(association):
    association.association_status = HubCollector.AssociationStatus.REJECTED
    association.responded_at = timezone.now()
    association.save()
    user = association.collector.user
    user.account_status = User.AccountStatus.REJECTED
    user.save(update_fields=['account_status'])
