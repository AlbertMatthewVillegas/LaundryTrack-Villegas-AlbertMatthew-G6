from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from core.money import ZERO
from orders.models import Order


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = 'CASH', 'Cash'
        GCASH = 'GCASH', 'GCash'
        OTHER = 'OTHER', 'Other'

    payment_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name='payments')
    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    payment_method = models.CharField(max_length=10, choices=Method.choices)
    reference_number = models.CharField(max_length=100, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='received_payments',
    )
    payment_date = models.DateTimeField(default=timezone.now)
    remarks = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ('-payment_date',)

    def clean(self):
        super().clean()
        if not self.order_id or self.amount_paid is None:
            return

        existing_amount = Decimal('0.00')
        if self.pk:
            existing_amount = (
                type(self).objects.filter(pk=self.pk, order=self.order_id)
                .values_list('amount_paid', flat=True)
                .first()
                or ZERO
            )
        if self.amount_paid > self.order.remaining_balance + existing_amount:
            raise ValidationError({'amount_paid': 'Payment cannot exceed the remaining balance.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        # Set when an Admin moves a payment that was recorded on the wrong order.
        previous_order = (
            Order.objects.filter(payments=self.pk).exclude(pk=self.order_id).first()
            if self.pk
            else None
        )
        super().save(*args, **kwargs)
        self.order.recalculate_payment_status()
        if previous_order:
            previous_order.recalculate_payment_status()

    def delete(self, *args, **kwargs):
        order = self.order
        result = super().delete(*args, **kwargs)
        order.recalculate_payment_status()
        return result

    def __str__(self):
        return f'{self.order.order_number}: {self.amount_paid}'
