from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from customers.models import Customer
from orders.models import Order, OrderItem
from payments.models import Payment
from services.models import ServiceType


class OrderCalculationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username='counter', password='safe-password')
        self.customer = Customer.objects.create(
            first_name='Taylor',
            last_name='Laundry',
            contact_number='555-0100',
        )
        self.service = ServiceType.objects.create(name='Wash and Fold', price_per_kg='5.25')
        self.order = Order.objects.create(
            order_number='LT-20261206-0001',
            customer=self.customer,
            created_by=self.user,
            due_date=timezone.now() + timedelta(days=1),
        )

    def test_order_number_is_generated_and_unique(self):
        another_order = Order.objects.create(
            customer=self.customer,
            created_by=self.user,
            due_date=timezone.now() + timedelta(days=1),
        )

        self.assertRegex(self.order.order_number, r'^LT-\d{8}-\d{4,}$')
        self.assertNotEqual(self.order.order_number, another_order.order_number)

    def test_order_item_snapshots_service_price_and_recalculates_order_totals(self):
        item = OrderItem.objects.create(
            order=self.order,
            service=self.service,
            description='shirts',
            weight=Decimal('2.50'),
        )

        self.assertEqual(item.unit_price, Decimal('5.25'))
        self.assertEqual(item.subtotal, Decimal('13.13'))
        self.order.refresh_from_db()
        self.assertEqual(self.order.total_weight, Decimal('2.50'))
        self.assertEqual(self.order.total_amount, Decimal('13.13'))

        self.service.price_per_kg = Decimal('9.00')
        self.service.save()
        item.weight = Decimal('3.00')
        item.save()
        self.order.refresh_from_db()

        self.assertEqual(item.unit_price, Decimal('5.25'))
        self.assertEqual(item.subtotal, Decimal('15.75'))
        self.assertEqual(self.order.total_weight, Decimal('3.00'))
        self.assertEqual(self.order.total_amount, Decimal('15.75'))

    def test_partial_payments_update_balance_and_reject_overpayment(self):
        OrderItem.objects.create(
            order=self.order,
            service=self.service,
            description='shirts',
            weight=Decimal('2.00'),
        )
        payment = Payment.objects.create(
            order=self.order,
            amount_paid=Decimal('5.00'),
            payment_method=Payment.Method.CASH,
            received_by=self.user,
        )
        self.order.refresh_from_db()

        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PARTIAL)
        self.assertEqual(self.order.remaining_balance, Decimal('5.50'))

        payment.amount_paid = Decimal('10.51')
        with self.assertRaises(ValidationError):
            payment.full_clean()

        Payment.objects.create(
            order=self.order,
            amount_paid=Decimal('5.50'),
            payment_method=Payment.Method.GCASH,
            received_by=self.user,
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(self.order.remaining_balance, Decimal('0.00'))
