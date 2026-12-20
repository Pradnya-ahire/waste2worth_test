"""
Django admin screens for requests.

DEMO STOPGAP: the real Hub (Module 3) and Collector (Module 4) screens will move requests through
their statuses and enter actual weights. Until they exist, the actions below let you do the same
thing by hand so the customer's tracking page can be shown working.
"""
from django.contrib import admin, messages

from .models import PickupRequest, RequestItem, RequestPhoto, RequestStatusLog
from .services import calculate_final_values, change_request_status


class RequestItemInline(admin.TabularInline):
    model = RequestItem
    extra = 0
    can_delete = False
    readonly_fields = ('material', 'approx_quantity', 'estimated_value', 'applied_buying_rate')
    fields = ('material', 'approx_quantity', 'applied_buying_rate', 'estimated_value',
              'actual_weight', 'final_value')

    def has_add_permission(self, request, obj=None):
        return False


class StatusLogInline(admin.TabularInline):
    model = RequestStatusLog
    extra = 0
    can_delete = False
    readonly_fields = ('old_status', 'new_status', 'remarks', 'changed_at')

    def has_add_permission(self, request, obj=None):
        return False


def _status_action(status_value, label):
    def action(modeladmin, request, queryset):
        for pickup in queryset:
            change_request_status(pickup, status_value, remarks='Updated by admin (demo)')
        modeladmin.message_user(request, f'{queryset.count()} request(s) set to "{label}".', messages.SUCCESS)
    action.short_description = f'Set status: {label}'
    action.__name__ = f'set_status_{status_value.lower()}'
    return action


@admin.register(PickupRequest)
class PickupRequestAdmin(admin.ModelAdmin):
    list_display = ('request_id', 'customer', 'hub', 'request_type', 'request_status',
                    'preferred_datetime', 'created_at')
    list_filter = ('request_status', 'request_type', 'hub')
    search_fields = ('customer__user__full_name', 'customer__user__email', 'hub__hub_name')
    readonly_fields = ('customer', 'hub', 'request_type', 'preferred_datetime', 'pickup_address', 'created_at')
    inlines = [RequestItemInline, StatusLogInline]
    actions = ['calculate_final_amounts'] + [
        _status_action(value, label) for value, label in PickupRequest.Status.choices
    ]

    @admin.action(description='Calculate final amounts from actual weights (demo helper)')
    def calculate_final_amounts(self, request, queryset):
        updated = sum(calculate_final_values(p) for p in queryset)
        self.message_user(request, f'Final amount calculated for {updated} item(s).', messages.SUCCESS)


admin.site.register(RequestPhoto)
