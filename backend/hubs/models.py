"""
Module 3 (Collection Hub) tables from the Data Dictionary:
    HUB_INVENTORY        -> HubInventory
    COLLECTOR_ASSIGNMENT -> CollectorAssignment
"""
from django.db import models

from accounts.models import CollectionHub, ScrapCollector
from catalog.models import ScrapMaterial
from customers.models import PickupRequest


class HubInventory(models.Model):
    """HUB_INVENTORY: how much of each material a hub currently holds (one row per hub + material)."""

    inventory_id = models.AutoField(primary_key=True)
    hub = models.ForeignKey(CollectionHub, on_delete=models.CASCADE, db_column='hub_id', related_name='inventory')
    material = models.ForeignKey(ScrapMaterial, on_delete=models.PROTECT, db_column='material_id',
                                 related_name='hub_inventory')
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'hub_inventory'
        ordering = ['material__material_name']
        constraints = [models.UniqueConstraint(fields=['hub', 'material'], name='unique_inventory_per_hub_material')]

    def __str__(self):
        return f'{self.hub.hub_name}: {self.material.material_name} {self.quantity} kg'


class CollectorAssignment(models.Model):
    """COLLECTOR_ASSIGNMENT: which collector got which request. Reassignment keeps the old row."""

    class Status(models.TextChoices):
        ASSIGNED = 'ASSIGNED', 'Assigned'
        REASSIGNED = 'REASSIGNED', 'Reassigned (replaced)'
        COMPLETED = 'COMPLETED', 'Completed'

    assignment_id = models.AutoField(primary_key=True)
    request = models.ForeignKey(PickupRequest, on_delete=models.CASCADE, db_column='request_id',
                                related_name='assignments')
    collector = models.ForeignKey(ScrapCollector, on_delete=models.PROTECT, db_column='collector_user_id',
                                  related_name='assignments')
    assignment_status = models.CharField(max_length=20, choices=Status.choices, default=Status.ASSIGNED)
    assigned_at = models.DateTimeField(auto_now_add=True)
    # Running number per hub. The collector who holds the highest number got the latest pickup,
    # so the next one goes to whoever comes after them (Round-Robin).
    round_robin_seq = models.PositiveIntegerField()

    class Meta:
        db_table = 'collector_assignment'
        ordering = ['assigned_at', 'assignment_id']

    def __str__(self):
        return f'Request #{self.request_id} -> {self.collector.user.full_name} [{self.assignment_status}]'
