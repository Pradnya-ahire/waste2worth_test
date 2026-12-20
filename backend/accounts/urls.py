
from django.contrib.auth.views import (
    LogoutView,
    PasswordResetDoneView,
    PasswordResetConfirmView,
    PasswordResetCompleteView,
)
from django.urls import path, reverse_lazy

from . import views

app_name = 'accounts'

urlpatterns = [
    # Public pages
    path('', views.HomeView.as_view(), name='home'),

    # Registration
    path('register/', views.RegisterRoleView.as_view(), name='register'),
    path('register/customer/', views.CustomerRegisterView.as_view(), name='register_customer'),
    path('register/collector/', views.CollectorRegisterView.as_view(), name='register_collector'),
    path('register/hub/', views.HubRegisterView.as_view(), name='register_hub'),

    # Login and logout
    path('login/', views.UserLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),

    # Password recovery
    path('password-reset/', views.password_recovery_choice, name='password_reset'),

    path(
        'password-reset/email/',
        views.CustomPasswordResetView.as_view(),
        name='password_reset_email'
    ),

    path(
        'password-reset/email/sent/',
        PasswordResetDoneView.as_view(
            template_name='accounts/password_reset_done.html'
        ),
        name='password_reset_done'
    ),

    

    path(
        'password-reset/confirm/<uidb64>/<token>/',
        PasswordResetConfirmView.as_view(
            template_name='accounts/password_reset_confirm.html',
            success_url=reverse_lazy('accounts:password_reset_complete')
        ),
        name='password_reset_confirm'
    ),

    path(
        'password-reset/complete/',
        PasswordResetCompleteView.as_view(
            template_name='accounts/password_reset_complete.html'
        ),
        name='password_reset_complete'
    ),

    # Role dashboards
    path('dashboard/', views.dashboard_redirect, name='dashboard'),
    path('dashboard/customer/', views.customer_dashboard, name='customer_dashboard'),
    path('dashboard/collector/', views.collector_dashboard, name='collector_dashboard'),
    path('dashboard/hub/', views.hub_dashboard, name='hub_dashboard'),
    path('dashboard/admin/', views.admin_dashboard, name='admin_dashboard'),
]
