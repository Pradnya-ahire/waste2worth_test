"""Module 4 views: everything an approved Scrap Collector can do."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import HubCollector, User
from customers.models import PickupRequest
from hubs.services import WorkflowError
from . import services

COLLECTOR = User.Role.SCRAP_COLLECTOR
S = PickupRequest.Status

TABS = [
    ('active', 'To do', [S.APPROVED, S.ON_THE_WAY, S.COLLECTED]),
    ('hub', 'With hub', [S.SUBMITTED_TO_HUB]),
    ('done', 'Completed', [S.COMPLETED]),
    ('all', 'All', None),
]


def _collector(request):
    return request.user.collector_profile


def _mine(request, pk):
    return get_object_or_404(services.assigned_pickups(_collector(request)), pk=pk)


@role_required(COLLECTOR)
def dashboard(request):
    collector = _collector(request)
    mine = services.assigned_pickups(collector)
    association = collector.hub_associations.filter(
        association_status=HubCollector.AssociationStatus.APPROVED).select_related('hub').first()
    return render(request, 'collectors/dashboard.html', {
        'collector': collector,
        'hub': association.hub if association else None,
        'todo': mine.filter(request_status=S.APPROVED).count(),
        'on_the_way': mine.filter(request_status=S.ON_THE_WAY).count(),
        'to_submit': mine.filter(request_status=S.COLLECTED).count(),
        'completed': mine.filter(request_status=S.COMPLETED).count(),
        'next_up': mine.filter(request_status__in=[S.APPROVED, S.ON_THE_WAY, S.COLLECTED]).order_by(
            'preferred_datetime')[:5],
    })


@role_required(COLLECTOR)
def pickup_list(request):
    tab = request.GET.get('tab', 'active')
    keys = {t[0]: t[2] for t in TABS}
    if tab not in keys:
        tab = 'active'
    mine = services.assigned_pickups(_collector(request))
    qs = mine.filter(request_status__in=keys[tab]) if keys[tab] else mine
    tabs = [(k, label, mine.filter(request_status__in=st).count() if st else mine.count())
            for k, label, st in TABS]
    return render(request, 'collectors/pickup_list.html', {'requests': qs, 'tabs': tabs, 'current_tab': tab})


@role_required(COLLECTOR)
def pickup_detail(request, pk):
    pickup = _mine(request, pk)
    return render(request, 'collectors/pickup_detail.html', {
        'pickup': pickup,
        'payment': getattr(pickup, 'payment', None),
        'can_start': pickup.request_status == S.APPROVED,
        'can_collect': pickup.request_status == S.ON_THE_WAY,
        'can_pay': pickup.request_status == S.COLLECTED and pickup.is_sell
                   and hasattr(pickup, 'payment') and not pickup.payment.is_completed,
        'can_submit': pickup.request_status == S.COLLECTED and (
            not pickup.is_sell or (hasattr(pickup, 'payment') and pickup.payment.is_completed)),
    })


def _act(request, pk, action, success):
    pickup = _mine(request, pk)
    try:
        action(pickup)
    except WorkflowError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, success)
    return redirect('collectors:pickup_detail', pk=pk)


@role_required(COLLECTOR)
@require_POST
def start(request, pk):
    return _act(request, pk, lambda p: services.start_pickup(p, _collector(request)),
                'Status updated: On the way.')


@role_required(COLLECTOR)
@require_POST
def collect(request, pk):
    def action(pickup):
        weights = services.parse_weights(pickup, request.POST)
        services.record_collection(pickup, _collector(request), weights)
    return _act(request, pk, action, 'Scrap collected. Final amount calculated from the actual weight.')


@role_required(COLLECTOR)
@require_POST
def pay(request, pk):
    return _act(request, pk, lambda p: services.complete_payment(p, _collector(request)),
                'Payment marked as completed.')


@role_required(COLLECTOR)
@require_POST
def submit(request, pk):
    return _act(request, pk, lambda p: services.submit_to_hub(p, _collector(request)),
                'Scrap submitted to the hub. The hub will verify it.')
