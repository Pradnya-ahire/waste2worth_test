"""
Django admin site (/django-admin/).

In Module 1 this is the TEMPORARY approval screen:
  * Admin approves / rejects Collection Hubs   (Collection Hubs list -> Actions)
  * Hub approves / rejects Collector requests  (Hub-collector requests -> Actions)
Modules 3 and 5 will provide proper screens that call the same services.py functions.
"""
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from . import services
from .models import AdminProfile, CollectionHub, Customer, HubCollector, ScrapCollector, User


class UserCreationAdminForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('email', 'full_name', 'phone', 'role', 'account_status')


class UserChangeAdminForm(UserChangeForm):
    class Meta:
        model = User
        fields = '__all__'


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm

    list_display = ('user_id', 'full_name', 'email', 'phone', 'role', 'account_status', 'is_active')
    list_filter = ('role', 'account_status', 'is_active', 'is_staff')
    search_fields = ('full_name', 'email', 'phone')
    ordering = ('user_id',)
    readonly_fields = ('created_at', 'last_login')

    fieldsets = (
        ('Login Credentials', {'fields': ('email', 'password')}),
        ('Personal Info', {'fields': ('full_name', 'phone')}),
        ('Role & Account Status', {'fields': ('role', 'account_status')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important Dates', {'fields': ('last_login', 'created_at')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'full_name', 'phone', 'role', 'account_status',
                       'password1', 'password2', 'is_active', 'is_staff'),
        }),
    )

    @admin.action(description='Activate selected accounts')
    def activate(self, request, queryset):
        # Hubs/collectors go back to APPROVED, everyone else to ACTIVE.
        approved_roles = (User.Role.COLLECTION_HUB, User.Role.SCRAP_COLLECTOR)
        queryset.filter(role__in=approved_roles).update(account_status=User.AccountStatus.APPROVED)
        queryset.exclude(role__in=approved_roles).update(account_status=User.AccountStatus.ACTIVE)

    @admin.action(description='Deactivate selected accounts')
    def deactivate(self, request, queryset):
        queryset.exclude(pk=request.user.pk).update(account_status=User.AccountStatus.INACTIVE)

    actions = ['activate', 'deactivate']


@admin.register(CollectionHub)
class CollectionHubAdmin(admin.ModelAdmin):
    list_display = ('hub_id', 'hub_name', 'area', 'pin_code', 'approval_status', 'registered_at', 'approved_by_admin')
    list_filter = ('approval_status',)
    search_fields = ('hub_name', 'area', 'pin_code', 'user__email')
    actions = ['approve_selected', 'reject_selected']

    @admin.action(description='Approve selected hubs')
    def approve_selected(self, request, queryset):
        for hub in queryset:
            services.approve_hub(hub, request.user)
        self.message_user(request, f'{queryset.count()} hub(s) approved.', messages.SUCCESS)

    @admin.action(description='Reject selected hubs')
    def reject_selected(self, request, queryset):
        for hub in queryset:
            services.reject_hub(hub)
        self.message_user(request, f'{queryset.count()} hub(s) rejected.', messages.WARNING)


@admin.register(HubCollector)
class HubCollectorAdmin(admin.ModelAdmin):
    list_display = ('association_id', 'collector', 'hub', 'association_status', 'requested_at', 'responded_at')
    list_filter = ('association_status', 'hub')
    actions = ['approve_selected', 'reject_selected']

    @admin.action(description='Approve selected collector requests')
    def approve_selected(self, request, queryset):
        for association in queryset:
            services.approve_collector_request(association)
        self.message_user(request, f'{queryset.count()} collector request(s) approved.', messages.SUCCESS)

    @admin.action(description='Reject selected collector requests')
    def reject_selected(self, request, queryset):
        for association in queryset:
            services.reject_collector_request(association)
        self.message_user(request, f'{queryset.count()} collector request(s) rejected.', messages.WARNING)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('user', 'city', 'pin_code')
    search_fields = ('user__full_name', 'user__email', 'pin_code')


@admin.register(ScrapCollector)
class ScrapCollectorAdmin(admin.ModelAdmin):
    list_display = ('user', 'vehicle_no', 'availability_status')
    list_filter = ('availability_status',)


admin.site.register(AdminProfile)
