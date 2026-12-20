"""Business rules for Module 5 (Admin): rates, materials and account activation."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import ProtectedError
from django.utils import timezone

from accounts.models import HubCollector, User
from catalog.models import MaterialRate, ScrapMaterial
from catalog.services import get_current_rate
from hubs.services import WorkflowError


@transaction.atomic
def save_material(name, description, market_rate, buying_rate, material=None):
    """Create or edit a material and make the given rates current from today."""
    name = (name or '').strip()
    if not name:
        raise WorkflowError('Material name is required.')
    clash = ScrapMaterial.objects.filter(material_name__iexact=name)
    if material:
        clash = clash.exclude(pk=material.pk)
    if clash.exists():
        raise WorkflowError(f'"{name}" already exists.')
    if market_rate <= 0 or buying_rate <= 0:
        raise WorkflowError('Rates must be more than 0.')
    if buying_rate > market_rate:
        raise WorkflowError('The company buying rate cannot be higher than the market rate.')
    if material is None:
        material = ScrapMaterial.objects.create(material_name=name, description=description or None)
    else:
        material.material_name, material.description = name, description or None
        material.save()
    set_rates(material, market_rate, buying_rate)
    return material


@transaction.atomic
def set_rates(material, market_rate, buying_rate):
    """Make new rates current from today. The old rate row is closed (effective_to) so history is kept.

    Requests already made keep their own applied_buying_rate, so old amounts never change.
    """
    today = timezone.localdate()
    current = get_current_rate(material, today)
    if current and current.market_rate == market_rate and current.company_buying_rate == buying_rate:
        return current
    if current and current.effective_from == today:          # edited twice on the same day: just update
        current.market_rate, current.company_buying_rate = market_rate, buying_rate
        current.save()
        return current
    if current:
        current.effective_to = today - timedelta(days=1)
        current.save(update_fields=['effective_to'])
    return MaterialRate.objects.create(
        material=material, market_rate=market_rate, company_buying_rate=buying_rate, effective_from=today)


def delete_material(material):
    try:
        material.delete()
    except ProtectedError:
        raise WorkflowError('This material is used in pickup requests or hub stock, so it cannot be removed.')


def deactivate_user(user):
    if user.role not in (User.Role.CUSTOMER, User.Role.SCRAP_COLLECTOR):
        raise WorkflowError('Only customer and collector accounts can be changed here.')
    user.account_status = User.AccountStatus.INACTIVE
    user.save(update_fields=['account_status'])


def activate_user(user):
    """Give the account back the status it had before: ACTIVE for customers, APPROVED/PENDING for collectors."""
    if user.role == User.Role.CUSTOMER:
        user.account_status = User.AccountStatus.ACTIVE
    elif user.role == User.Role.SCRAP_COLLECTOR:
        approved = HubCollector.objects.filter(
            collector__user=user, association_status=HubCollector.AssociationStatus.APPROVED).exists()
        user.account_status = User.AccountStatus.APPROVED if approved else User.AccountStatus.PENDING
    else:
        raise WorkflowError('Only customer and collector accounts can be changed here.')
    user.save(update_fields=['account_status'])
