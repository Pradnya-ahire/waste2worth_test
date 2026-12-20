"""Business rules for Module 4 (Scrap Collector)."""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from customers.models import PickupRequest, RequestStatusLog
from customers.services import calculate_final_values, change_request_status, money
from hubs.models import CollectorAssignment
from hubs.services import WorkflowError, require_status
from .models import Payment

S = PickupRequest.Status


def assigned_pickups(collector):
    """Requests whose CURRENT assignment belongs to this collector (finished ones included)."""
    return (PickupRequest.objects
            .filter(assignments__collector=collector,
                    assignments__assignment_status__in=[CollectorAssignment.Status.ASSIGNED,
                                                        CollectorAssignment.Status.COMPLETED])
            .select_related('customer__user', 'hub').prefetch_related('items__material').distinct()
            .order_by('-created_at'))


def ensure_owner(pickup, collector):
    """A collector may only act on a request that is currently assigned to them."""
    if not pickup.assignments.filter(collector=collector,
                                     assignment_status=CollectorAssignment.Status.ASSIGNED).exists():
        raise WorkflowError('This pickup is not assigned to you.')


def _note(pickup, remarks):
    RequestStatusLog.objects.create(
        request=pickup, old_status=pickup.request_status, new_status=pickup.request_status, remarks=remarks)


@transaction.atomic
def start_pickup(pickup, collector):
    ensure_owner(pickup, collector)
    require_status(pickup, S.APPROVED)
    change_request_status(pickup, S.ON_THE_WAY, f'Collector {collector.user.full_name} is on the way')


def parse_weights(pickup, raw):
    """raw = {item_id: '3.5'}. Returns {item_id: Decimal}. Every item needs a weight above 0."""
    weights = {}
    for item in pickup.items.all():
        text = (raw.get(f'weight_{item.request_item_id}') or '').strip()
        try:
            value = Decimal(text)
        except (InvalidOperation, ValueError):
            raise WorkflowError(f'Enter a weight in kg for {item.material.material_name}.')
        if value <= 0 or value > Decimal('99999999'):
            raise WorkflowError(f'The weight of {item.material.material_name} must be more than 0 kg.')
        weights[item.request_item_id] = money(value)      # normal half-up rounding, 2 decimals
    return weights


@transaction.atomic
def record_collection(pickup, collector, weights):
    """Scrap collected: save actual weights, work out the final amount, and (Sell) prepare the payment."""
    ensure_owner(pickup, collector)
    require_status(pickup, S.ON_THE_WAY)
    for item in pickup.items.all():
        item.actual_weight = weights[item.request_item_id]
        item.save(update_fields=['actual_weight'])
    calculate_final_values(pickup)
    change_request_status(pickup, S.COLLECTED, 'Scrap collected and weighed')
    if pickup.is_sell:
        total = sum((i.final_value or Decimal('0')) for i in pickup.items.all())
        Payment.objects.update_or_create(
            request=pickup, defaults={'paid_by_collector': collector, 'amount': total,
                                      'payment_status': Payment.Status.PENDING})


@transaction.atomic
def complete_payment(pickup, collector):
    """The collector has paid the customer in cash. Only for Sell requests."""
    ensure_owner(pickup, collector)
    require_status(pickup, S.COLLECTED)
    if not pickup.is_sell:
        raise WorkflowError('Donations have no payment.')
    payment = pickup.payment
    payment.payment_status = Payment.Status.PAYMENT_COMPLETED
    payment.paid_by_collector = collector
    payment.paid_at = timezone.now()
    payment.save()
    _note(pickup, f'Cash payment of Rs {payment.amount} completed')
    return payment


@transaction.atomic
def submit_to_hub(pickup, collector):
    ensure_owner(pickup, collector)
    require_status(pickup, S.COLLECTED)
    if pickup.is_sell and not (hasattr(pickup, 'payment') and pickup.payment.is_completed):
        raise WorkflowError('Complete the cash payment before submitting the scrap to the hub.')
    change_request_status(pickup, S.SUBMITTED_TO_HUB, 'Scrap submitted to the hub')
