"""Module 2 views: everything a logged-in Customer can do."""
from django.contrib import messages
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required
from accounts.models import CollectionHub, User
from catalog.services import materials_with_rates
from .forms import PickupRequestForm
from .models import PickupRequest, RequestItem
from .services import create_pickup_request, find_hubs

CUSTOMER = User.Role.CUSTOMER

# Statuses that mean "nothing more will happen" (used for the Active / Completed filters)
FINISHED = [PickupRequest.Status.COMPLETED, PickupRequest.Status.REJECTED]


def _my_requests(request):
    """Only the logged-in customer's own requests (this is what keeps customers' data private)."""
    return PickupRequest.objects.filter(customer=request.user.customer_profile)


# ------------------------------------------------------------------- dashboard
@role_required(CUSTOMER)
def customer_dashboard(request):
    mine = _my_requests(request)
    earned = RequestItem.objects.filter(
        request__customer=request.user.customer_profile,
        request__request_type=PickupRequest.RequestType.SELL,
        request__request_status=PickupRequest.Status.COMPLETED,
    ).aggregate(total=Sum('final_value'))['total']
    return render(request, 'dashboards/customer.html', {
        'profile': request.user.customer_profile,
        'total_requests': mine.count(),
        'active_requests': mine.exclude(request_status__in=FINISHED).count(),
        'completed_requests': mine.filter(request_status=PickupRequest.Status.COMPLETED).count(),
        'total_earned': earned or 0,
        'recent_requests': mine.select_related('hub').prefetch_related('items')[:5],
    })


# ---------------------------------------------------- materials and rates page
@role_required(CUSTOMER)
def rates(request):
    return render(request, 'customers/rates.html', {'rows': materials_with_rates()})


# ----------------------------------------------------------- find / pick a hub
@role_required(CUSTOMER)
def hub_search(request):
    profile = request.user.customer_profile
    # First visit: start with the customer's own PIN code, which they can change.
    query = request.GET.get('q', profile.pin_code).strip()
    return render(request, 'customers/find_hubs.html', {
        'query': query,
        'results': find_hubs(query),
        'searched': bool(query),
    })


# ------------------------------------------------------------- new request
@role_required(CUSTOMER)
def create_request(request, hub_id):
    hub = get_object_or_404(CollectionHub, pk=hub_id, approval_status=CollectionHub.ApprovalStatus.APPROVED)
    profile = request.user.customer_profile

    if request.method == 'POST':
        form = PickupRequestForm(request.POST, request.FILES)
        if form.is_valid():
            pickup = create_pickup_request(
                customer=profile, hub=hub,
                request_type=form.cleaned_data['request_type'],
                pickup_address=form.cleaned_data['pickup_address'],
                preferred_datetime=form.cleaned_data['preferred_datetime'],
                items=form.cleaned_data['items'],
            )
            messages.success(request, f'Request #{pickup.request_id} sent to {hub.hub_name}. '
                                      'You can track it here.')
            return redirect('customers:request_detail', pk=pickup.request_id)
        messages.error(request, 'Please fix the highlighted problems. '
                                '(Photos have to be selected again after an error.)')
    else:
        form = PickupRequestForm(initial={
            'pickup_address': f'{profile.address}, {profile.city} {profile.pin_code}',
        })
    return render(request, 'customers/create_request.html', {'form': form, 'hub': hub})


# -------------------------------------------------------------------- history
@role_required(CUSTOMER)
def request_history(request):
    current = request.GET.get('filter', 'all')
    requests_qs = _my_requests(request).select_related('hub').prefetch_related('items__material')
    if current == 'active':
        requests_qs = requests_qs.exclude(request_status__in=FINISHED)
    elif current == 'completed':
        requests_qs = requests_qs.filter(request_status=PickupRequest.Status.COMPLETED)
    elif current == 'rejected':
        requests_qs = requests_qs.filter(request_status=PickupRequest.Status.REJECTED)
    else:
        current = 'all'
    return render(request, 'customers/request_history.html', {
        'requests': requests_qs,
        'current_filter': current,
        'filters': [('all', 'All'), ('active', 'Active'), ('completed', 'Completed'), ('rejected', 'Rejected')],
    })


def _own_request_or_404(request, pk):
    queryset = _my_requests(request).select_related('hub').prefetch_related(
        'items__material', 'items__photos', 'status_logs')
    return get_object_or_404(queryset, pk=pk)


# ------------------------------------------------- one request: details + tracking
@role_required(CUSTOMER)
def request_detail(request, pk):
    pickup = _own_request_or_404(request, pk)
    return render(request, 'customers/request_detail.html', {
        'pickup': pickup,
        'steps': pickup.tracker_steps(),
        'has_actual_weights': pickup.actual_weight_total is not None,
    })


@role_required(CUSTOMER)
def request_status(request, pk):
    """Tiny JSON answer used by the tracking page to notice status changes by itself."""
    pickup = _own_request_or_404(request, pk)
    return JsonResponse({
        'status': pickup.request_status,
        'label': pickup.get_request_status_display(),
        'log_count': pickup.status_logs.count(),
    })
