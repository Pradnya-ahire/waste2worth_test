from django.contrib import admin

from .models import MaterialRate, ScrapMaterial


class MaterialRateInline(admin.TabularInline):
    model = MaterialRate
    extra = 0


@admin.register(ScrapMaterial)
class ScrapMaterialAdmin(admin.ModelAdmin):
    list_display = ('material_id', 'material_name', 'description')
    search_fields = ('material_name',)
    inlines = [MaterialRateInline]


@admin.register(MaterialRate)
class MaterialRateAdmin(admin.ModelAdmin):
    list_display = ('material', 'market_rate', 'company_buying_rate', 'effective_from', 'effective_to')
    list_filter = ('material',)
