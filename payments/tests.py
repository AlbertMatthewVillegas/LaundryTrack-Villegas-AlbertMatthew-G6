from django.urls import reverse

from core.testing import ShopTestCase
from orders.models import Order
from services.models import ServiceType

from .models import Payment

PaymentStatus = Order.PaymentStatus


class PaymentTests(ShopTestCase):
    def post(self, order, amount, **fields):
        return self.client.post(
            self.url('payment_create', order),
            {'amount_paid': amount, 'payment_method': 'CASH', **fields},
        )

    def test_partial_then_full_payment(self):
        order = self.make_order()
        self.post(order, '30.00', payment_method='GCASH', reference_number='REF-1')
        order.refresh_from_db()
        self.assertEqual(order.payment_status, PaymentStatus.PARTIAL)
        payment = order.payments.get()
        self.assertEqual((payment.payment_method, payment.reference_number), ('GCASH', 'REF-1'))
        self.assertEqual(payment.received_by, self.staff)
        self.assertContains(self.client.get(self.url('order_detail', order)), '₱40.00')
        self.post(order, '40.00')
        order.refresh_from_db()
        self.assertEqual(order.payment_status, PaymentStatus.PAID)

    def test_invalid_amounts_are_rejected(self):
        order = self.make_order()
        self.assertContains(
            self.post(order, '70.01'), 'cannot exceed the remaining balance', status_code=400
        )
        for amount in ('0', '-5', '', 'abc'):
            with self.subTest(amount=amount):
                self.assertEqual(self.post(order, amount).status_code, 400)
        self.assertFalse(Payment.objects.exists())

    def test_unpaid_list(self):
        paid, partial, unpaid = self.make_order(), self.make_order(), self.make_order()
        self.pay(paid, '70.00')
        self.pay(partial, '1.00')
        response = self.client.get(reverse('unpaid_orders'))
        self.assertEqual(list(response.context['page']), [partial, unpaid])

    def test_free_order_has_nothing_to_pay(self):
        free = ServiceType.objects.create(name='Free Rewash', price_per_kg='0.00')
        order = self.make_order(service=free)
        self.assertEqual(order.payment_status, PaymentStatus.PAID)
