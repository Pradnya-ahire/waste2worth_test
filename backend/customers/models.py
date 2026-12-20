"""
Module 2 (Customer) database tables - names and columns follow the Data Dictionary:
PICKUP_REQUEST, REQUEST_ITEM, REQUEST_PHOTO, REQUEST_STATUS_LOG.

Module 2 CREATES requests. Modules 3 and 4 (Hub / Collector) UPDATE them, using the
functions in customers/services.py so every status change is also written to the log.
"""
from decimal import Decimal

from django.db import models

from accounts.models import CollectionHub, Customer
from catalog.models import ScrapMaterial


class PickupRequest(models.Model):
    """PICKUP_REQUEST table: one Sell or Donate request sent to one hub."""

    class RequestType(models.TextChoices):
        SELL = 'SELL', 'Sell'
        DONATE = 'DONATE', 'Donate'

    # The 7 status values suggested in the Data Dictionary (the shared "contract" with Anjali).
    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Requested'
        APPROVED = 'APPROVED', 'Approved by hub'
        REJECTED = 'REJECTED', 'Rejected by hub'
        ON_THE_WAY = 'ON_THE_WAY', 'Collector on the way'
        COLLECTED = 'COLLECTED', 'Scrap collected'
        SUBMITTED_TO_HUB = 'SUBMITTED_TO_HUB', 'Submitted to hub'
        COMPLETED = 'COMPLETED', 'Completed'

    # The normal order a request moves through (REJECTED is a dead end, shown separately).
    PROGRESS = [
        Status.REQUESTED, Status.APPROVED, Status.ON_THE_WAY,
        Status.COLLECTED, Status.SUBMITTED_TO_HUB, Status.COMPLETED,
    ]

    request_id = models.AutoField(primary_key=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, db_column='customer_user_id',
        related_name='pickup_requests',
    )
    hub = models.ForeignKey(
        CollectionHub, on_delete=models.PROTECT, db_column='hub_id',
        related_name='pickup_requests',
    )
    request_type = models.CharField(max_length=10, choices=RequestType.choices)
    preferred_datetime = models.DateTimeField()
    pickup_address = models.CharField(max_length=255)
    request_status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.REQUESTED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'pickup_request'
        ordering = ['-created_at', '-request_id']

    def __str__(self):
        return f'Request #{self.request_id} ({self.get_request_type_display()}, {self.request_status})'

    @property
    def is_sell(self):
        return self.request_type == self.RequestType.SELL

    # ----- money / weight totals (calculated from the items) -----
    @property
    def estimated_total(self):
        """Total estimated value (Sell only). None for Donate."""
        if not self.is_sell:
            return None
        return sum((i.estimated_value or Decimal('0')) for i in self.items.all())

    @property
    def final_total(self):
        """Final amount, once the collector has entered actual weights. None until then."""
        values = [i.final_value for i in self.items.all() if i.final_value is not None]
        return sum(values, Decimal('0')) if values else None

    @property
    def actual_weight_total(self):
        weights = [i.actual_weight for i in self.items.all() if i.actual_weight is not None]
        return sum(weights, Decimal('0')) if weights else None

    def tracker_steps(self):
        """Steps for the progress bar: [(code, label, 'done' | 'current' | 'todo')]. None if rejected."""
        if self.request_status == self.Status.REJECTED:
            return None
        labels = dict(self.Status.choices)
        current = self.PROGRESS.index(self.request_status)
        finished = self.request_status == self.Status.COMPLETED
        steps = []
        for position, code in enumerate(self.PROGRESS):
            if position < current or finished:
                state = 'done'
            elif position == current:
                state = 'current'
            else:
                state = 'todo'
            steps.append((code, labels[code], state))
        return steps


class RequestItem(models.Model):
    """REQUEST_ITEM table: one material inside a request."""

    request_item_id = models.AutoField(primary_key=True)
    request = models.ForeignKey(
        PickupRequest, on_delete=models.CASCADE, db_column='request_id', related_name='items')
    material = models.ForeignKey(
        ScrapMaterial, on_delete=models.PROTECT, db_column='material_id', related_name='request_items')
    approx_quantity = models.DecimalField(max_digits=10, decimal_places=2)          # customer's guess (kg)
    estimated_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    actual_weight = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)  # Module 4
    final_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)    # Module 4
    # Rate per kg that was applied. Saved when the request is made so the price shown to the
    # customer never changes behind their back if the Admin edits the rates later.
    applied_buying_rate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'request_item'
        ordering = ['request_item_id']

    def __str__(self):
        return f'{self.material.material_name} ~{self.approx_quantity} kg (request #{self.request_id})'


class RequestPhoto(models.Model):
    """REQUEST_PHOTO table: photo(s) of one material item. The file lives in media/scrap_photos/."""

    photo_id = models.AutoField(primary_key=True)
    request_item = models.ForeignKey(
        RequestItem, on_delete=models.CASCADE, db_column='request_item_id', related_name='photos')
    photo_path = models.ImageField(upload_to='scrap_photos/%Y/%m/', max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'request_photo'

    def __str__(self):
        return f'Photo {self.photo_id} for item {self.request_item_id}'


class RequestStatusLog(models.Model):
    """REQUEST_STATUS_LOG table: the history shown to the customer as a timeline."""

    log_id = models.AutoField(primary_key=True)
    request = models.ForeignKey(
        PickupRequest, on_delete=models.CASCADE, db_column='request_id', related_name='status_logs')
    old_status = models.CharField(max_length=50, null=True, blank=True)
    new_status = models.CharField(max_length=50)
    remarks = models.CharField(max_length=255, null=True, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'request_status_log'
        ordering = ['changed_at', 'log_id']

    def __str__(self):
        return f'#{self.request_id}: {self.old_status} -> {self.new_status}'

    @property
    def new_status_label(self):
        return dict(PickupRequest.Status.choices).get(self.new_status, self.new_status)
