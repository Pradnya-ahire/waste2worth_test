"""Module 5 views: everything the platform Admin can do."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts import services as account_services
from accounts.decorators import role_required
from accounts.models import CollectionHub, User
from catalog.models import ScrapMaterial
from catalog.services import materials_with_rates
from customers.models import PickupRequest
from hubs.models import HubInventory
from hubs.services import WorkflowError
from . import services

ADMIN = User.Role.ADMIN
S = PickupRequest.Status


def _money(text, label):
    try:
        return Decimal((text or '').strip()).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        raise WorkflowError(f'{label} must be a number.')


# --------------------------------------------------------------- dashboard
@role_required(ADMIN)
def dashboard(request):
    requests = PickupRequest.objects.all()
    return render(request, 'adminpanel/dashboard.html', {
        'total_customers': User.objects.filter(role=User.Role.CUSTOMER).count(),
        'total_collectors': User.objects.filter(role=User.Role.SCRAP_COLLECTOR).count(),
        'total_hubs': CollectionHub.objects.filter(approval_status='APPROVED').count(),
        'pending_hubs': CollectionHub.objects.filter(approval_status='PENDING').count(),
        'total_requests': requests.count(),
        'open_requests': requests.exclude(request_status__in=[S.COMPLETED, S.REJECTED]).count(),
        'completed_requests': requests.filter(request_status=S.COMPLETED).count(),
        'status_counts': [(label, requests.filter(request_status=code).count())
                          for code, label in S.choices],
        'recent': requests.select_related('customer__user', 'hub')[:6],
    })


# ------------------------------------------------------------ hub approvals
@role_required(ADMIN)
def hub_list(request):
    hubs = CollectionHub.objects.select_related('user').order_by('-registered_at')
    return render(request, 'adminpanel/hubs.html', {
        'pending': hubs.filter(approval_status='PENDING'),
        'decided': hubs.exclude(approval_status='PENDING'),
    })


@role_required(ADMIN)
@require_POST
def hub_decide(request, hub_id, decision):
    if decision not in ('approve', 'reject'):
        raise Http404
    hub = get_object_or_404(CollectionHub, pk=hub_id, approval_status='PENDING')
    if decision == 'approve':
        account_services.approve_hub(hub, request.user)
        messages.success(request, f'{hub.hub_name} approved. It can log in and receive requests now.')
    elif decision == 'reject':
        account_services.reject_hub(hub)
        messages.success(request, f'{hub.hub_name} rejected.')
    return redirect('adminpanel:hubs')


# -------------------------------------------------------------------- users
@role_required(ADMIN)
def user_list(request):
    role = request.GET.get('role', 'CUSTOMER')
    if role not in (User.Role.CUSTOMER, User.Role.SCRAP_COLLECTOR):
        role = User.Role.CUSTOMER
    query = request.GET.get('q', '').strip()
    users = User.objects.filter(role=role).order_by('-created_at')
    if query:
        users = users.filter(Q(full_name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query))
    return render(request, 'adminpanel/users.html', {
        'users': users, 'role': role, 'query': query,
        'roles': [(User.Role.CUSTOMER, 'Customers'), (User.Role.SCRAP_COLLECTOR, 'Collectors')],
    })


@role_required(ADMIN)
@require_POST
def user_toggle(request, user_id):
    user = get_object_or_404(User, pk=user_id, role__in=[User.Role.CUSTOMER, User.Role.SCRAP_COLLECTOR])
    try:
        if user.account_status == User.AccountStatus.INACTIVE:
            services.activate_user(user)
            messages.success(request, f'{user.full_name} activated.')
        else:
            services.deactivate_user(user)
            messages.success(request, f'{user.full_name} deactivated. They can no longer log in.')
    except WorkflowError as error:
        messages.error(request, str(error))
    return redirect(f'{reverse("adminpanel:users")}?role={user.role}')


# ---------------------------------------------------------------- materials
@role_required(ADMIN)
def material_list(request):
    return render(request, 'adminpanel/materials.html', {'rows': materials_with_rates()})


@role_required(ADMIN)
def material_form(request, material_id=None):
    material = get_object_or_404(ScrapMaterial, pk=material_id) if material_id else None
    current = dict(materials_with_rates()).get(material) if material else None
    if request.method == 'POST':
        try:
            services.save_material(
                request.POST.get('material_name'), request.POST.get('description'),
                _money(request.POST.get('market_rate'), 'Market rate'),
                _money(request.POST.get('company_buying_rate'), 'Company buying rate'),
                material=material)
        except WorkflowError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, 'Material saved. The new rates apply to new requests from now on.')
            return redirect('adminpanel:materials')
    return render(request, 'adminpanel/material_form.html', {
        'material': material, 'rate': current, 'post': request.POST if request.method == 'POST' else None,
    })


@role_required(ADMIN)
@require_POST
def material_delete(request, material_id):
    material = get_object_or_404(ScrapMaterial, pk=material_id)
    try:
        services.delete_material(material)
        messages.success(request, f'{material.material_name} removed.')
    except WorkflowError as error:
        messages.error(request, str(error))
    return redirect('adminpanel:materials')


# --------------------------------------------------------------- monitoring
@role_required(ADMIN)
def request_list(request):
    qs = PickupRequest.objects.select_related('customer__user', 'hub').prefetch_related(
        'items__material', 'assignments__collector__user')
    status, hub_id, kind = request.GET.get('status', ''), request.GET.get('hub', ''), request.GET.get('type', '')
    if status in S.values:
        qs = qs.filter(request_status=status)
    if hub_id.isdigit():
        qs = qs.filter(hub_id=hub_id)
    if kind in PickupRequest.RequestType.values:
        qs = qs.filter(request_type=kind)
    return render(request, 'adminpanel/requests.html', {
        'requests': qs, 'statuses': S.choices, 'hubs': CollectionHub.objects.order_by('hub_name'),
        'f_status': status, 'f_hub': hub_id, 'f_type': kind,
        'types': PickupRequest.RequestType.choices,
    })


@role_required(ADMIN)
def request_detail(request, pk):
    pickup = get_object_or_404(
        PickupRequest.objects.select_related('customer__user', 'hub').prefetch_related(
            'items__material', 'items__photos', 'status_logs', 'assignments__collector__user'), pk=pk)
    return render(request, 'adminpanel/request_detail.html', {
        'pickup': pickup, 'payment': getattr(pickup, 'payment', None),
    })


@role_required(ADMIN)
def inventory(request):
    return render(request, 'adminpanel/inventory.html', {
        'rows': HubInventory.objects.select_related('hub', 'material').order_by('hub__hub_name', 'material__material_name'),
    })
