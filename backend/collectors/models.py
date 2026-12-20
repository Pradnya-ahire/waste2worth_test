"""Module 4 (Scrap Collector) table from the Data Dictionary: PAYMENT (Sell requests only)."""
from django.db import models

from accounts.models import ScrapCollector
from customers.models import PickupRequest


class Payment(models.Model):
    """PAYMENT: the cash the collector hands to the customer. Donate requests never get a row."""

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PAYMENT_COMPLETED = 'PAYMENT_COMPLETED', 'Payment completed'

    class Mode(models.TextChoices):
        CASH = 'CASH', 'Cash'

    payment_id = models.AutoField(primary_key=True)
    request = models.OneToOneField(PickupRequest, on_delete=models.CASCADE, db_column='request_id',
                                   related_name='payment')
    paid_by_collector = models.ForeignKey(ScrapCollector, on_delete=models.PROTECT,
                                          db_column='paid_by_collector_user_id', related_name='payments')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    payment_mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.CASH)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'payment'

    def __str__(self):
        return f'Payment for request #{self.request_id}: Rs {self.amount} [{self.payment_status}]'

    @property
    def is_completed(self):
        return self.payment_status == self.Status.PAYMENT_COMPLETED
