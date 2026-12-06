from decimal import Decimal, ROUND_HALF_UP
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone


class Customer(models.Model):
    customer_id = models.AutoField(primary_key=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    contact_number = models.CharField(max_length=30)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('last_name', 'first_name')

    def __str__(self):
        return f'{self.first_name} {self.last_name}'


class ServiceType(models.Model):
    service_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    price_per_kg = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    minimum_weight = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class Order(models.Model):
    class Status(models.TextChoices):
        RECEIVED = 'RECEIVED', 'Received'
        WASHING = 'WASHING', 'Washing'
        DRYING = 'DRYING', 'Drying'
        FOLDING = 'FOLDING', 'Folding'
        READY_FOR_PICKUP = 'READY_FOR_PICKUP', 'Ready for Pickup'
        CLAIMED = 'CLAIMED', 'Claimed'

    class PaymentStatus(models.TextChoices):
        UNPAID = 'UNPAID', 'Unpaid'
        PARTIAL = 'PARTIAL', 'Partial'
        PAID = 'PAID', 'Paid'

    order_id = models.AutoField(primary_key=True)
    order_number = models.CharField(max_length=40, unique=True, blank=True)
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name='orders',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_orders',
    )
    total_weight = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED)
    payment_status = models.CharField(
        max_length=10,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    date_received = models.DateTimeField(default=timezone.now)
    due_date = models.DateTimeField()
    date_claimed = models.DateTimeField(null=True, blank=True)
    claimed_by_name = models.CharField(max_length=150, blank=True)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-date_received',)

    def __str__(self):
        return self.order_number

    def save(self, *args, **kwargs):
        if not self._state.adding:
            return super().save(*args, **kwargs)

        using = kwargs.get('using') or 'default'
        with transaction.atomic(using=using):
            self.order_number = f'TMP-{uuid.uuid4().hex}'
            super().save(*args, **kwargs)
            received_date = timezone.localtime(self.date_received).strftime('%Y%m%d')
            self.order_number = f'LT-{received_date}-{self.pk:04d}'
            super().save(update_fields=('order_number', 'updated_at'), using=using)

    @property
    def remaining_balance(self):
        paid = self.payments.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0.00')
        return max(self.total_amount - paid, Decimal('0.00'))

    @property
    def is_overdue(self):
        return self.due_date < timezone.now() and self.status != self.Status.CLAIMED

    def recalculate_totals(self):
        totals = self.items.aggregate(weight=Sum('weight'), amount=Sum('subtotal'))
        self.total_weight = totals['weight'] or Decimal('0.00')
        self.total_amount = totals['amount'] or Decimal('0.00')
        self.save(update_fields=('total_weight', 'total_amount', 'updated_at'))
        self.recalculate_payment_status()

    def recalculate_payment_status(self):
        paid = self.payments.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0.00')
        if paid >= self.total_amount and self.total_amount > 0:
            self.payment_status = self.PaymentStatus.PAID
        elif paid > 0:
            self.payment_status = self.PaymentStatus.PARTIAL
        else:
            self.payment_status = self.PaymentStatus.UNPAID
        self.save(update_fields=('payment_status', 'updated_at'))


class OrderItem(models.Model):
    order_item_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    service = models.ForeignKey(
        ServiceType,
        on_delete=models.PROTECT,
        related_name='order_items',
    )
    description = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField(null=True, blank=True)
    weight = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, editable=False)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, editable=False)

    class Meta:
        ordering = ('order_item_id',)

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.unit_price = Decimal(str(self.service.price_per_kg))
        else:
            previous = type(self).objects.only('service_id', 'unit_price').get(pk=self.pk)
            if previous.service_id != self.service_id:
                self.unit_price = Decimal(str(self.service.price_per_kg))
            else:
                self.unit_price = Decimal(str(previous.unit_price))
        self.subtotal = (Decimal(str(self.weight)) * self.unit_price).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )
        update_fields = kwargs.get('update_fields')
        if update_fields is not None:
            kwargs['update_fields'] = set(update_fields) | {'unit_price', 'subtotal'}
        super().save(*args, **kwargs)
        self.order.recalculate_totals()

    def delete(self, *args, **kwargs):
        order = self.order
        result = super().delete(*args, **kwargs)
        order.recalculate_totals()
        return result

    def __str__(self):
        return f'{self.order.order_number}: {self.description}'


class OrderStatusHistory(models.Model):
    history_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='status_history')
    old_status = models.CharField(
        max_length=20,
        choices=Order.Status.choices,
        null=True,
        blank=True,
    )
    new_status = models.CharField(max_length=20, choices=Order.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='order_status_changes',
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    remarks = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ('changed_at', 'history_id')

    def __str__(self):
        return f'{self.order.order_number}: {self.get_new_status_display()}'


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
                type(self).objects.filter(pk=self.pk).values_list('amount_paid', flat=True).first()
                or Decimal('0.00')
            )
        if self.amount_paid > self.order.remaining_balance + existing_amount:
            raise ValidationError({'amount_paid': 'Payment cannot exceed the remaining balance.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
        self.order.recalculate_payment_status()

    def delete(self, *args, **kwargs):
        order = self.order
        result = super().delete(*args, **kwargs)
        order.recalculate_payment_status()
        return result

    def __str__(self):
        return f'{self.order.order_number}: {self.amount_paid}'
