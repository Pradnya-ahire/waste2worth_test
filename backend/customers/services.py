"""
Business logic for pickup requests, kept out of the views so other modules can reuse it.

 * create_pickup_request()  - used by Module 2 (customer submits a request)
 * change_request_status()  - Modules 3 and 4 MUST use this to move a request forward, so the
                              customer's timeline (RequestStatusLog) is always updated.
 * calculate_final_values() - final amount = actual weight x the rate applied to the item.
                              The Collector module (4) calls it after entering actual weights.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from accounts.models import CollectionHub
from .models import PickupRequest, RequestItem, RequestPhoto, RequestStatusLog


def money(value):
    """Round to 2 decimals the normal way (half up), e.g. 2.675 -> 2.68."""
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ hub search
def find_hubs(query):
    """Approved hubs matching an area name or PIN code, best match first.

    Returns a list of (hub, match_label). Match order:
      0 - same PIN code / same area name
      1 - partial PIN, or the text appears in the area / hub name / address
      2 - same PIN region (first 3 digits equal), i.e. "nearby"
    """
    query = (query or '').strip()
    if not query:
        return []
    results = []
    for hub in CollectionHub.objects.filter(approval_status=CollectionHub.ApprovalStatus.APPROVED):
        rank = label = None
        if query.isdigit():
            if hub.pin_code == query:
                rank, label = 0, 'Same PIN code'
            elif len(query) < 6 and hub.pin_code.startswith(query):
                rank, label = 1, 'PIN code starts with ' + query
            elif len(query) >= 3 and hub.pin_code[:3] == query[:3]:
                rank, label = 2, 'Nearby (same PIN region)'
        else:
            text = query.lower()
            if text == hub.area.lower():
                rank, label = 0, 'Same area'
            elif text in hub.area.lower() or text in hub.hub_name.lower() or text in hub.address.lower():
                rank, label = 1, 'Matches your search'
        if rank is not None:
            results.append((rank, hub.hub_name.lower(), hub, label))
    results.sort(key=lambda row: (row[0], row[1]))
    return [(hub, label) for _, _, hub, label in results]


# ---------------------------------------------------------------- new request
@transaction.atomic
def create_pickup_request(*, customer, hub, request_type, pickup_address, preferred_datetime, items):
    """Save a request with its items, photos and first log entry (all or nothing).

    `items` is a list of dicts: {'material', 'quantity', 'photo', 'rate'}.
    For SELL the estimated value is quantity x company buying rate. DONATE has no money at all.
    """
    pickup = PickupRequest.objects.create(
        customer=customer, hub=hub, request_type=request_type,
        pickup_address=pickup_address, preferred_datetime=preferred_datetime,
    )
    for entry in items:
        rate = estimate = None
        if request_type == PickupRequest.RequestType.SELL:
            rate = entry['rate'].company_buying_rate
            estimate = money(entry['quantity'] * rate)
        item = RequestItem.objects.create(
            request=pickup, material=entry['material'], approx_quantity=entry['quantity'],
            estimated_value=estimate, applied_buying_rate=rate,
        )
        RequestPhoto.objects.create(request_item=item, photo_path=entry['photo'])
    RequestStatusLog.objects.create(
        request=pickup, old_status=None, new_status=PickupRequest.Status.REQUESTED,
        remarks='Request submitted by customer',
    )
    return pickup


# ------------------------------------------------------- used by Modules 3 and 4
@transaction.atomic
def change_request_status(pickup_request, new_status, remarks=''):
    """Move a request to a new status AND record it in the status log. Returns the request."""
    if new_status not in PickupRequest.Status.values:
        raise ValueError(f'Unknown status: {new_status}')
    old_status = pickup_request.request_status
    if old_status == new_status:
        return pickup_request
    pickup_request.request_status = new_status
    pickup_request.save(update_fields=['request_status'])
    RequestStatusLog.objects.create(
        request=pickup_request, old_status=old_status, new_status=new_status,
        remarks=remarks or None,
    )
    return pickup_request


@transaction.atomic
def calculate_final_values(pickup_request):
    """For every item that has an actual weight: final_value = actual_weight x applied rate.

    Sell requests only. Returns how many items were updated.
    """
    if not pickup_request.is_sell:
        return 0
    updated = 0
    for item in pickup_request.items.exclude(actual_weight__isnull=True).exclude(applied_buying_rate__isnull=True):
        item.final_value = money(item.actual_weight * item.applied_buying_rate)
        item.save(update_fields=['final_value'])
        updated += 1
    return updated
