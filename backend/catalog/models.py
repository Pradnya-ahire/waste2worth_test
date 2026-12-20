"""
Reference data shared by every module: which scrap materials exist and what they are worth.

OWNER NOTE: the Admin module (Module 5) manages this data. Module 2 only READS it.
Anjali: build the admin screens on top of these two models - do not create new ones.
"""
from django.db import models


class ScrapMaterial(models.Model):
    """SCRAP_MATERIAL table."""

    material_id = models.AutoField(primary_key=True)
    material_name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'scrap_material'
        ordering = ['material_name']

    def __str__(self):
        return self.material_name


class MaterialRate(models.Model):
    """MATERIAL_RATE table: market reference rate + company buying rate (both per kg).

    The company buying rate is the SAME for every approved hub. A rate row is "current"
    when effective_from <= today and (effective_to is empty or effective_to >= today).
    """

    rate_id = models.AutoField(primary_key=True)
    material = models.ForeignKey(
        ScrapMaterial, on_delete=models.CASCADE, related_name='rates', db_column='material_id'
    )
    market_rate = models.DecimalField(max_digits=10, decimal_places=2)
    company_buying_rate = models.DecimalField(max_digits=10, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(blank=True, null=True)

    class Meta:
        db_table = 'material_rate'
        ordering = ['material__material_name', '-effective_from']

    def __str__(self):
        return f'{self.material.material_name}: buy Rs {self.company_buying_rate}/kg from {self.effective_from}'
