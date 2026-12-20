
"""
Views = the controller of Module 1.
They handle requests and return the required pages.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordResetView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import FormView, RedirectView, TemplateView

from .decorators import role_required
from .forms import (
    CollectorRegistrationForm,
    CustomerRegistrationForm,
    HubRegistrationForm,
    LoginForm,
)
from .models import CollectionHub, HubCollector, User


# -------------------------------------------------
# Public pages

class HomeView(TemplateView):
    template_name = 'home.html'


class RegisterRoleView(RedirectView):
    pattern_name = 'accounts:register_customer'


class RegistrationView(FormView):
    success_url = reverse_lazy('accounts:login')
    success_message = ''
    role_title = ''
    active_role = ''

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('accounts:dashboard')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.save()
        messages.success(self.request, self.success_message)
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['role_title'] = self.role_title
        context['active_role'] = self.active_role
        return context


class CustomerRegisterView(RegistrationView):
    form_class = CustomerRegistrationForm
    template_name = 'accounts/register_customer.html'
    role_title = 'Customer'
    active_role = 'customer'
    success_message = 'Account created successfully! Please log in.'


class CollectorRegisterView(RegistrationView):
    form_class = CollectorRegistrationForm
    template_name = 'accounts/register_collector.html'
    role_title = 'Scrap Collector'
    active_role = 'collector'
    success_message = (
        'Registration submitted! Your selected hub must approve your account '
        'before you can log in.'
    )


class HubRegisterView(RegistrationView):
    form_class = HubRegistrationForm
    template_name = 'accounts/register_hub.html'
    role_title = 'Collection Hub'
    active_role = 'hub'
    success_message = (
        'Registration submitted! The admin must approve your hub '
        'before you can log in.'
    )


# -------------------------------------------------
# Login

class UserLoginView(LoginView):
    authentication_form = LoginForm
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True


@login_required
def dashboard_redirect(request):
    return redirect(request.user.dashboard_url_name)


# -------------------------------------------------
# Role-based dashboards

@role_required(User.Role.CUSTOMER)
def customer_dashboard(request):
    from customers.views import customer_dashboard as customer_module_dashboard
    return customer_module_dashboard(request)

@role_required(User.Role.SCRAP_COLLECTOR)
def collector_dashboard(request):
    collector = request.user.collector_profile
    association = collector.hub_associations.select_related('hub').first()

    return render(request, 'dashboards/collector.html', {
        'profile': collector,
        'association': association,
    })


@role_required(User.Role.COLLECTION_HUB)
def hub_dashboard(request):
    hub = request.user.hub_profile

    pending = hub.collector_associations.filter(
        association_status=HubCollector.AssociationStatus.PENDING
    ).count()

    approved = hub.collector_associations.filter(
        association_status=HubCollector.AssociationStatus.APPROVED
    ).count()

    return render(request, 'dashboards/hub.html', {
        'hub': hub,
        'pending_collectors': pending,
        'approved_collectors': approved,
    })


@role_required(User.Role.ADMIN)
def admin_dashboard(request):
    return render(request, 'dashboards/admin.html', {
        'total_customers': User.objects.filter(
            role=User.Role.CUSTOMER
        ).count(),

        'total_collectors': User.objects.filter(
            role=User.Role.SCRAP_COLLECTOR
        ).count(),

        'total_hubs': CollectionHub.objects.count(),

        'pending_hubs': CollectionHub.objects.filter(
            approval_status=CollectionHub.ApprovalStatus.PENDING
        ).count(),
    })


# -------------------------------------------------
# Password recovery

def password_recovery_choice(request):
    return render(request, 'accounts/password_reset.html')


class CustomPasswordResetView(PasswordResetView):
    template_name = 'accounts/password_reset_email.html'
    email_template_name = 'accounts/password_reset_email_message.html'
    success_url = reverse_lazy('accounts:password_reset_done')


