"""
Business rules for Module 3 (Collection Hub). Views stay thin; every rule lives here so it can be tested.

Request life-cycle (statuses come from customers.models.PickupRequest.Status):

    REQUESTED --hub approves--> APPROVED (+ a collector is assigned by Round-Robin)
              --hub rejects---> REJECTED
    APPROVED --collector--> ON_THE_WAY -> COLLECTED -> SUBMITTED_TO_HUB
    SUBMITTED_TO_HUB --hub verifies--> COMPLETED (inventory goes up)

Status changes always go through customers.services.change_request_status so the customer's
timeline stays correct.
"""
from django.db import transaction
from django.db.models import F, Max
from django.utils import timezone

from accounts.models import CollectionHub, HubCollector, ScrapCollector, User
from customers.models import PickupRequest, RequestStatusLog
from customers.services import change_request_status
from .models import CollectorAssignment, HubInventory

S = PickupRequest.Status


class WorkflowError(Exception):
    """A step was attempted at the wrong time or by the wrong person. The message is shown to the user."""


def require_status(pickup, *allowed):
    if pickup.request_status not in allowed:
        raise WorkflowError(
            f'Request #{pickup.request_id} is "{pickup.get_request_status_display()}", '
            'so this step is not allowed now.')


# ------------------------------------------------------------------ collectors of a hub
def hub_collectors(hub, only_available=False):
    """Approved, active collectors who work for this hub, in a fixed order (by user id)."""
    qs = ScrapCollector.objects.filter(
        hub_associations__hub=hub,
        hub_associations__association_status=HubCollector.AssociationStatus.APPROVED,
        user__is_active=True,
        user__account_status__in=User.LOGIN_ALLOWED_STATUSES,
    ).select_related('user').order_by('user_id').distinct()
    if only_available:
        qs = qs.filter(availability_status=ScrapCollector.Availability.AVAILABLE)
    return qs


def set_availability(hub, collector, available):
    if not hub_collectors(hub).filter(pk=collector.pk).exists():
        raise WorkflowError('This collector is not an approved member of your hub.')
    collector.availability_status = (
        ScrapCollector.Availability.AVAILABLE if available else ScrapCollector.Availability.UNAVAILABLE)
    collector.save(update_fields=['availability_status'])


def current_assignment(pickup):
    return pickup.assignments.filter(assignment_status=CollectorAssignment.Status.ASSIGNED).select_related(
        'collector__user').last()


# ------------------------------------------------------------------ Round-Robin
def _next_sequence(hub):
    top = CollectorAssignment.objects.filter(request__hub=hub).aggregate(m=Max('round_robin_seq'))['m']
    return (top or 0) + 1


def _log(pickup, remarks):
    """A timeline note that does not change the status (for example 'assigned to Ravi')."""
    RequestStatusLog.objects.create(
        request=pickup, old_status=pickup.request_status, new_status=pickup.request_status, remarks=remarks)


@transaction.atomic
def assign_round_robin(pickup):
    """Give an APPROVED request to the next AVAILABLE collector after the one who got the previous pickup.

    Collectors are kept in a fixed order. We look at who received this hub's latest assignment and walk
    forward (wrapping around) until we find an available collector. Returns the new CollectorAssignment,
    or None when nobody is available (the hub can assign later).
    """
    require_status(pickup, S.APPROVED)
    if current_assignment(pickup):
        raise WorkflowError('This request already has a collector.')
    hub = CollectionHub.objects.select_for_update().get(pk=pickup.hub_id)   # two approvals can't pick the same person
    pool = list(hub_collectors(hub))
    if not pool:
        return None
    last = (CollectorAssignment.objects.filter(request__hub=hub).order_by('-round_robin_seq').first())
    ids = [c.pk for c in pool]
    start = (ids.index(last.collector_id) + 1) if last and last.collector_id in ids else 0
    for step in range(len(pool)):
        candidate = pool[(start + step) % len(pool)]
        if candidate.availability_status == ScrapCollector.Availability.AVAILABLE:
            assignment = CollectorAssignment.objects.create(
                request=pickup, collector=candidate, round_robin_seq=_next_sequence(hub))
            _log(pickup, f'Assigned to collector {candidate.user.full_name}')
            return assignment
    return None


# ------------------------------------------------------------------ hub decisions
@transaction.atomic
def approve_request(pickup):
    """REQUESTED -> APPROVED, then assign a collector automatically. Returns the assignment or None."""
    require_status(pickup, S.REQUESTED)
    change_request_status(pickup, S.APPROVED, 'Approved by the hub')
    return assign_round_robin(pickup)


@transaction.atomic
def reject_request(pickup, reason):
    require_status(pickup, S.REQUESTED)
    reason = (reason or '').strip()
    if not reason:
        raise WorkflowError('Please give a short reason; the customer will see it.')
    change_request_status(pickup, S.REJECTED, reason[:255])


@transaction.atomic
def reassign_request(pickup, collector):
    """Move a not-yet-started request to another available collector of the same hub."""
    require_status(pickup, S.APPROVED)
    old = current_assignment(pickup)
    if old is None:
        raise WorkflowError('This request has no collector yet. Use "Assign automatically" first.')
    if collector.pk == old.collector_id:
        raise WorkflowError('Choose a different collector.')
    if not hub_collectors(pickup.hub, only_available=True).filter(pk=collector.pk).exists():
        raise WorkflowError('That collector is not available at this hub.')
    old.assignment_status = CollectorAssignment.Status.REASSIGNED
    old.save(update_fields=['assignment_status'])
    new = CollectorAssignment.objects.create(
        request=pickup, collector=collector, round_robin_seq=_next_sequence(pickup.hub))
    _log(pickup, f'Reassigned from {old.collector.user.full_name} to {collector.user.full_name}')
    return new


@transaction.atomic
def verify_and_complete(pickup, remarks=''):
    """The hub has checked the scrap and weight the collector brought: add it to stock and finish."""
    require_status(pickup, S.SUBMITTED_TO_HUB)
    items = list(pickup.items.select_related('material'))
    if not items or any(i.actual_weight is None for i in items):
        raise WorkflowError('Actual weights are missing, so this request cannot be completed.')
    for item in items:
        inventory, _ = HubInventory.objects.select_for_update().get_or_create(
            hub=pickup.hub, material=item.material)
        inventory.quantity = F('quantity') + item.actual_weight
        inventory.save()
    pickup.assignments.filter(assignment_status=CollectorAssignment.Status.ASSIGNED).update(
        assignment_status=CollectorAssignment.Status.COMPLETED)
    change_request_status(pickup, S.COMPLETED, (remarks or 'Scrap verified and added to hub inventory')[:255])
    return pickup
