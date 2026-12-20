"""Module 3 views: everything an approved Collection Hub can do."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts import services as account_services
from accounts.decorators import role_required
from accounts.models import HubCollector, User
from customers.models import PickupRequest
from . import services
from .models import HubInventory
from .services import WorkflowError

HUB = User.Role.COLLECTION_HUB
S = PickupRequest.Status

REQUEST_TABS = [
    ('new', 'New', [S.REQUESTED]),
    ('active', 'In progress', [S.APPROVED, S.ON_THE_WAY, S.COLLECTED]),
    ('verify', 'To verify', [S.SUBMITTED_TO_HUB]),
    ('done', 'Completed', [S.COMPLETED]),
    ('rejected', 'Rejected', [S.REJECTED]),
    ('all', 'All', None),
]


def _hub(request):
    return request.user.hub_profile


def _own_request(request, pk):
    """Only requests addressed to THIS hub: another hub's data stays invisible (404)."""
    qs = (PickupRequest.objects.filter(hub=_hub(request))
          .select_related('customer__user', 'hub')
          .prefetch_related('items__material', 'items__photos', 'status_logs', 'assignments__collector__user'))
    return get_object_or_404(qs, pk=pk)


def _run(request, action, success):
    """Run a service call; show its message, or the WorkflowError text if the step is not allowed."""
    try:
        result = action()
    except WorkflowError as error:
        messages.error(request, str(error))
        return None
    messages.success(request, success)
    return result


# ---------------------------------------------------------------- dashboard
@role_required(HUB)
def dashboard(request):
    hub = _hub(request)
    mine = PickupRequest.objects.filter(hub=hub)
    counts = {tab: mine.filter(request_status__in=statuses).count()
              for tab, _, statuses in REQUEST_TABS if statuses}
    collectors = services.hub_collectors(hub)
    return render(request, 'hubs/dashboard.html', {
        'hub': hub,
        'counts': counts,
        'collector_total': collectors.count(),
        'collector_available': collectors.filter(availability_status='AVAILABLE').count(),
        'pending_collectors': hub.collector_associations.filter(
            association_status=HubCollector.AssociationStatus.PENDING).count(),
        'stock_total': sum((i.quantity for i in hub.inventory.all()), 0),
        'recent': mine.select_related('customer__user').prefetch_related('items__material')[:6],
    })


# ----------------------------------------------------------------- requests
@role_required(HUB)
def request_list(request):
    tab = request.GET.get('tab', 'new')
    qs = PickupRequest.objects.filter(hub=_hub(request)).select_related('customer__user').prefetch_related(
        'items__material', 'assignments__collector__user')
    keys = {t[0]: t[2] for t in REQUEST_TABS}
    if tab not in keys:
        tab = 'new'
    if keys[tab]:
        qs = qs.filter(request_status__in=keys[tab])
    base = PickupRequest.objects.filter(hub=_hub(request))
    tabs = [(key, label, base.filter(request_status__in=st).count() if st else base.count())
            for key, label, st in REQUEST_TABS]
    return render(request, 'hubs/request_list.html', {
        'requests': qs, 'tabs': tabs, 'current_tab': tab,
    })


@role_required(HUB)
def request_detail(request, pk):
    pickup = _own_request(request, pk)
    assignment = services.current_assignment(pickup)
    return render(request, 'hubs/request_detail.html', {
        'pickup': pickup,
        'assignment': assignment,
        'available_collectors': services.hub_collectors(pickup.hub, only_available=True).exclude(
            pk=assignment.collector_id if assignment else None),
        'can_decide': pickup.request_status == S.REQUESTED,
        'can_assign': pickup.request_status == S.APPROVED and assignment is None,
        'can_reassign': pickup.request_status == S.APPROVED and assignment is not None,
        'can_verify': pickup.request_status == S.SUBMITTED_TO_HUB,
        'payment': getattr(pickup, 'payment', None),
    })


@role_required(HUB)
@require_POST
def request_approve(request, pk):
    pickup = _own_request(request, pk)
    try:
        assignment = services.approve_request(pickup)
    except WorkflowError as error:
        messages.error(request, str(error))
    else:
        if assignment:
            messages.success(request, f'Request #{pk} approved and assigned to '
                                      f'{assignment.collector.user.full_name} (Round-Robin).')
        else:
            messages.warning(request, f'Request #{pk} approved, but no collector is available right now. '
                                      'Mark a collector Available and use "Assign automatically".')
    return redirect('hubs:request_detail', pk=pk)


@role_required(HUB)
@require_POST
def request_reject(request, pk):
    pickup = _own_request(request, pk)
    _run(request, lambda: services.reject_request(pickup, request.POST.get('reason')),
         f'Request #{pk} rejected.')
    return redirect('hubs:request_detail', pk=pk)


@role_required(HUB)
@require_POST
def request_assign(request, pk):
    pickup = _own_request(request, pk)
    try:
        assignment = services.assign_round_robin(pickup)
    except WorkflowError as error:
        messages.error(request, str(error))
    else:
        if assignment:
            messages.success(request, f'Assigned to {assignment.collector.user.full_name}.')
        else:
            messages.warning(request, 'No collector is available right now.')
    return redirect('hubs:request_detail', pk=pk)


@role_required(HUB)
@require_POST
def request_reassign(request, pk):
    pickup = _own_request(request, pk)
    collector = services.hub_collectors(_hub(request)).filter(pk=request.POST.get('collector') or 0).first()
    if collector is None:
        messages.error(request, 'Please choose a collector.')
    else:
        _run(request, lambda: services.reassign_request(pickup, collector),
             f'Request #{pk} reassigned to {collector.user.full_name}.')
    return redirect('hubs:request_detail', pk=pk)


@role_required(HUB)
@require_POST
def request_verify(request, pk):
    pickup = _own_request(request, pk)
    _run(request, lambda: services.verify_and_complete(pickup, request.POST.get('remarks')),
         f'Request #{pk} verified and completed. Stock updated.')
    return redirect('hubs:request_detail', pk=pk)


# --------------------------------------------------------------- collectors
@role_required(HUB)
def collector_list(request):
    hub = _hub(request)
    rows = []
    for collector in services.hub_collectors(hub):
        open_jobs = collector.assignments.filter(
            request__hub=hub, assignment_status='ASSIGNED',
            request__request_status__in=[S.APPROVED, S.ON_THE_WAY, S.COLLECTED]).count()
        rows.append((collector, open_jobs))
    return render(request, 'hubs/collectors.html', {'rows': rows})


@role_required(HUB)
@require_POST
def collector_availability(request, user_id):
    hub = _hub(request)
    collector = get_object_or_404(services.hub_collectors(hub), pk=user_id)
    available = request.POST.get('available') == '1'
    _run(request, lambda: services.set_availability(hub, collector, available),
         f'{collector.user.full_name} is now {"Available" if available else "Unavailable"}.')
    return redirect('hubs:collectors')


@role_required(HUB)
def association_list(request):
    hub = _hub(request)
    associations = hub.collector_associations.select_related('collector__user').order_by(
        '-requested_at')
    return render(request, 'hubs/associations.html', {
        'pending': [a for a in associations if a.association_status == HubCollector.AssociationStatus.PENDING],
        'answered': [a for a in associations if a.association_status != HubCollector.AssociationStatus.PENDING],
    })


@role_required(HUB)
@require_POST
def association_respond(request, association_id, decision):
    if decision not in ('approve', 'reject'):
        raise Http404
    hub = _hub(request)
    association = get_object_or_404(hub.collector_associations, pk=association_id,
                                    association_status=HubCollector.AssociationStatus.PENDING)
    name = association.collector.user.full_name
    if decision == 'approve':
        account_services.approve_collector_request(association)
        messages.success(request, f'{name} joined your hub.')
    else:
        account_services.reject_collector_request(association)
        messages.success(request, f'{name} was rejected.')
    return redirect('hubs:associations')


# ---------------------------------------------------------------- inventory
@role_required(HUB)
def inventory(request):
    rows = _hub(request).inventory.select_related('material')
    return render(request, 'hubs/inventory.html', {
        'rows': rows, 'total': sum((r.quantity for r in rows), 0),
    })
