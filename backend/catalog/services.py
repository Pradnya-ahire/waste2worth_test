"""Small helpers for reading the current rates (used by Module 2, reusable by Modules 3-5)."""
from django.db.models import Q
from django.utils import timezone

from .models import MaterialRate, ScrapMaterial


def get_current_rate(material, on=None):
    """Return the MaterialRate that applies to `material` on a date (today by default), or None."""
    on = on or timezone.localdate()
    return (
        MaterialRate.objects
        .filter(material=material, effective_from__lte=on)
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=on))
        .order_by('-effective_from', '-rate_id')
        .first()
    )


def materials_with_rates(on=None):
    """List of (material, current_rate_or_None) for every material, ordered by name."""
    return [(m, get_current_rate(m, on)) for m in ScrapMaterial.objects.all()]
