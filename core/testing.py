"""Shared setup for tests that need a shop with staff, a customer, and services."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from customers.models import Customer
from orders.models import Order, OrderItem
from orders.services import log_creation
from payments.models import Payment
from services.models import ServiceType

User = get_user_model()


class ShopTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('owner', password='x', role=User.Role.ADMIN)
        cls.staff = User.objects.create_user('counter', password='x', role=User.Role.STAFF)
        cls.customer = Customer.objects.create(
            first_name='Ana', last_name='Reyes', contact_number='0917-123-4567'
        )
        cls.fold = ServiceType.objects.create(name='Wash and Fold', price_per_kg='35.00')
        cls.dry = ServiceType.objects.create(name='Dry Only', price_per_kg='20.00')

    def setUp(self):
        self.client.force_login(self.staff)

    def make_order(self, weight='2.00', customer=None, received=None, due=None, service=None):
        order = Order.objects.create(
            customer=customer or self.customer,
            created_by=self.staff,
            date_received=received or timezone.now(),
            due_date=due or timezone.now() + timedelta(days=1),
        )
        log_creation(order, self.staff)
        OrderItem.objects.create(
            order=order, service=service or self.fold, description='shirts', weight=weight
        )
        return order

    def pay(self, order, amount, when=None):
        return Payment.objects.create(
            order=order,
            amount_paid=Decimal(amount),
            payment_method=Payment.Method.CASH,
            received_by=self.staff,
            payment_date=when or timezone.now(),
        )

    def order_data(self, lines, initial=0, **fields):
        data = {
            'customer': self.customer.pk,
            'due_date': (timezone.localtime() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
            'remarks': '',
            'items-TOTAL_FORMS': len(lines),
            'items-INITIAL_FORMS': initial,
            **fields,
        }
        for index, line in enumerate(lines):
            for key, value in {'description': 'shirts', 'quantity': '', **line}.items():
                data[f'items-{index}-{key}'] = value
        return data

    def url(self, name, order):
        return reverse(name, args=[order.pk])
