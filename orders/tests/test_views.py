from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from core.testing import ShopTestCase
from customers.models import Customer
from orders.models import Order, OrderItem, OrderStatusHistory
from orders.services import change_status, claim_order
from services.models import ServiceType

Status = Order.Status
PaymentStatus = Order.PaymentStatus


class OrderTests(ShopTestCase):
    def create(self, lines, **fields):
        return self.client.post(reverse('order_create'), self.order_data(lines, **fields))

    def edit(self, order, lines, initial=1):
        return self.client.post(
            self.url('order_update', order), self.order_data(lines, initial=initial)
        )

    def line(self, item, **changes):
        return {
            'order_item_id': item.pk, 'service': item.service_id, 'weight': item.weight, **changes,
        }

    def test_create_computes_prices_and_ignores_submitted_ones(self):
        response = self.create([
            {'service': self.fold.pk, 'weight': '2.50', 'unit_price': '1', 'subtotal': '1'},
            {'service': self.dry.pk, 'weight': '1.25'},
        ], total_amount='1')
        order = Order.objects.get()
        self.assertRedirects(response, self.url('order_detail', order))
        self.assertEqual([i.subtotal for i in order.items.all()], [Decimal('87.50'), Decimal('25.00')])
        self.assertEqual(order.total_amount, Decimal('112.50'))
        self.assertEqual(order.total_weight, Decimal('3.75'))
        self.assertEqual(order.status, Status.RECEIVED)
        self.assertEqual(order.payment_status, PaymentStatus.UNPAID)
        self.assertEqual(order.created_by, self.staff)
        self.assertRegex(order.order_number, r'^LT-\d{8}-\d{4,}$')
        entry = order.status_history.get()
        self.assertEqual((entry.old_status, entry.new_status), (None, Status.RECEIVED))
        self.assertEqual(entry.changed_by, self.staff)

    def test_invalid_orders_are_not_saved(self):
        inactive = ServiceType.objects.create(name='Old', price_per_kg='1', is_active=False)
        good = {'service': self.fold.pk, 'weight': '2'}
        yesterday = (timezone.localtime() - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        cases = {
            'no lines': ([], {}),
            'blank line': ([{'service': '', 'weight': '', 'description': ''}], {}),
            'zero weight': ([{**good, 'weight': '0'}], {}),
            'no description': ([{**good, 'description': ''}], {}),
            'inactive service': ([{**good, 'service': inactive.pk}], {}),
            'past due date': ([good], {'due_date': yesterday}),
            'no customer': ([good], {'customer': ''}),
            'huge total': ([{**good, 'weight': '999999.99'}], {}),
        }
        ServiceType.objects.filter(pk=self.fold.pk).update(price_per_kg='99999999.00')
        for name, (lines, fields) in cases.items():
            with self.subTest(case=name):
                response = self.create(lines, **fields)
                self.assertContains(response, 'The order was not saved.')
                self.assertFalse(Order.objects.exists())

    def test_minimum_weight(self):
        ServiceType.objects.filter(pk=self.fold.pk).update(minimum_weight='3.00')
        response = self.create([{'service': self.fold.pk, 'weight': '2.99'}])
        self.assertContains(response, 'minimum of 3.00 kg')
        self.create([{'service': self.fold.pk, 'weight': '3.00'}])
        self.assertEqual(Order.objects.count(), 1)

    def test_edit_recomputes_total_at_the_original_price(self):
        order = self.make_order('2.00')
        item = order.items.get()
        ServiceType.objects.filter(pk=self.fold.pk).update(price_per_kg='50.00')
        ServiceType.objects.filter(pk=self.dry.pk).update(price_per_kg='30.00')
        response = self.edit(order, [
            self.line(item, weight='3.00'),
            {'service': self.fold.pk, 'weight': '1.00'},
            {'service': self.dry.pk, 'weight': '1.00'},
        ])
        self.assertRedirects(response, self.url('order_detail', order))
        order.refresh_from_db()
        # 4 kg at the original 35.00, and 1 kg of a newly added service at its current 30.00.
        self.assertEqual(order.total_amount, Decimal('170.00'))

    def test_replacing_a_line_keeps_the_original_price(self):
        order = self.make_order('2.00')
        ServiceType.objects.filter(pk=self.fold.pk).update(price_per_kg='50.00')
        self.edit(order, [
            self.line(order.items.get(), DELETE='on'),
            {'service': self.fold.pk, 'weight': '1.00'},
        ])
        order.refresh_from_db()
        self.assertEqual(order.total_amount, Decimal('35.00'))

    def test_changing_the_service_recomputes_the_total(self):
        order = self.make_order('2.00')
        self.edit(order, [self.line(order.items.get(), service=self.dry.pk)])
        order.refresh_from_db()
        self.assertEqual(order.total_amount, Decimal('40.00'))

    def test_order_using_a_retired_service_can_still_be_edited(self):
        order = self.make_order('2.00')
        ServiceType.objects.filter(pk=self.fold.pk).update(is_active=False, minimum_weight='5.00')
        response = self.edit(order, [self.line(order.items.get(), description='towels')])
        self.assertRedirects(response, self.url('order_detail', order))

    def test_edit_updates_payment_status_and_cannot_go_below_the_amount_paid(self):
        order = self.make_order('2.00')
        self.pay(order, '70.00')
        item = order.items.get()
        response = self.edit(order, [self.line(item, weight='1.00')])
        self.assertContains(response, 'less than the ₱70.00 already paid')
        order.refresh_from_db()
        self.assertEqual(order.total_amount, Decimal('70.00'))
        self.edit(order, [self.line(item, weight='3.00')])
        order.refresh_from_db()
        self.assertEqual(order.payment_status, PaymentStatus.PARTIAL)

    def test_every_line_cannot_be_removed(self):
        order = self.make_order()
        self.edit(order, [self.line(order.items.get(), DELETE='on')])
        self.assertEqual(order.items.count(), 1)

    def test_claimed_order_cannot_be_edited(self):
        order = self.make_order()
        claim_order(order, self.staff, 'Ana')
        response = self.edit(order, [self.line(order.items.get(), weight='9.00')])
        self.assertRedirects(response, self.url('order_detail', order))
        order.refresh_from_db()
        self.assertEqual(order.total_weight, Decimal('2.00'))

    def test_delete_is_blocked_only_by_payments(self):
        order, paid = self.make_order(), self.make_order()
        self.pay(paid, '10.00')
        self.client.post(self.url('order_delete', order))
        self.assertFalse(Order.objects.filter(pk=order.pk).exists())
        self.assertFalse(OrderItem.objects.filter(order_id=order.pk).exists())
        self.assertFalse(OrderStatusHistory.objects.filter(order_id=order.pk).exists())
        response = self.client.post(self.url('order_delete', paid))
        self.assertContains(response, 'has payments on record', status_code=409)
        self.assertTrue(Order.objects.filter(pk=paid.pk).exists())

    def test_receipt_shows_required_details_even_after_claiming(self):
        order = self.make_order('2.50')
        self.pay(order, '50.00')
        claim_order(order, self.staff, 'Ana')
        response = self.client.get(self.url('order_receipt', order))
        due = timezone.localtime(order.due_date)
        for text in (order.order_number, 'Ana Reyes', 'shirts', '2.50 kg', 'Wash and Fold',
                     '₱87.50', 'Partial', f'{due:%b} {due.day}, {due.year}'):
            self.assertContains(response, text)


class StatusTests(ShopTestCase):
    def test_status_change_is_logged_and_shown(self):
        order = self.make_order()
        self.client.post(
            self.url('order_update_status', order), {'status': 'WASHING', 'remarks': 'Machine 2'}
        )
        order.refresh_from_db()
        self.assertEqual(order.status, Status.WASHING)
        entry = order.status_history.last()
        self.assertEqual((entry.old_status, entry.new_status), (Status.RECEIVED, Status.WASHING))
        self.assertEqual(entry.changed_by, self.staff)
        self.assertIsNotNone(entry.changed_at)
        response = self.client.get(self.url('order_detail', order))
        self.assertContains(response, 'Received → Washing')
        self.assertContains(response, 'Machine 2')

    def test_claimed_same_and_unknown_statuses_are_refused(self):
        order = self.make_order()
        for value in ('CLAIMED', 'RECEIVED', 'LOST'):
            with self.subTest(status=value):
                self.client.post(self.url('order_update_status', order), {'status': value})
                order.refresh_from_db()
                self.assertEqual(order.status, Status.RECEIVED)
                self.assertEqual(order.status_history.count(), 1)

    def test_claim_records_who_and_when(self):
        order = self.make_order()
        self.pay(order, '70.00')
        response = self.client.get(self.url('order_claim', order))
        self.assertNotContains(response, 'still has a balance')
        self.client.post(self.url('order_claim', order), {'claimed_by_name': 'Leo Reyes'})
        order.refresh_from_db()
        self.assertEqual(order.status, Status.CLAIMED)
        self.assertEqual(order.claimed_by_name, 'Leo Reyes')
        self.assertIsNotNone(order.date_claimed)
        self.assertEqual(order.status_history.last().new_status, Status.CLAIMED)
        with self.assertRaises(ValidationError):
            change_status(order, Status.WASHING, self.staff)

    def test_claim_warns_about_a_balance_until_confirmed(self):
        order = self.make_order()
        url = self.url('order_claim', order)
        self.assertContains(self.client.get(url), 'still has a balance of ₱70.00')
        response = self.client.post(url, {'claimed_by_name': 'Ana'})
        self.assertContains(response, 'Confirm that you are releasing this order unpaid.')
        order.refresh_from_db()
        self.assertFalse(order.is_claimed)
        self.client.post(url, {'claimed_by_name': 'Ana', 'confirm_balance': 'on'})
        order.refresh_from_db()
        self.assertTrue(order.is_claimed)

    def test_overdue_flag(self):
        past = timezone.now() - timedelta(hours=1)
        late, done, current = self.make_order(due=past), self.make_order(due=past), self.make_order()
        claim_order(done, self.staff, 'Ana')
        self.assertEqual(list(Order.objects.overdue()), [late])
        self.assertEqual([o.is_overdue for o in (late, done, current)], [True, False, False])
        self.assertContains(self.client.get(self.url('order_detail', late)), 'badge overdue')
        self.assertNotContains(self.client.get(self.url('order_detail', done)), 'badge overdue')


class OrderSearchTests(ShopTestCase):
    def search(self, **params):
        return list(self.client.get(reverse('order_list'), params).context['page'])

    def test_search_filters_and_sorting_combine(self):
        ben = Customer.objects.create(first_name='Ben', last_name='Cruz', contact_number='5550100')
        now = timezone.now()
        old = self.make_order(received=now - timedelta(days=10), due=now - timedelta(days=8))
        new = self.make_order()
        bens = self.make_order(customer=ben, received=now - timedelta(days=5))
        self.pay(bens, '70.00')
        change_status(new, Status.WASHING, self.staff)
        day = timezone.localdate()

        self.assertEqual(self.search(), [new, bens, old])
        self.assertEqual(self.search(sort='date_received'), [old, bens, new])
        self.assertEqual(self.search(q=old.order_number), [old])
        self.assertEqual(self.search(q='ben cruz'), [bens])
        self.assertEqual(self.search(status='WASHING'), [new])
        self.assertEqual(self.search(payment_status='PAID'), [bens])
        self.assertEqual(self.search(payment_status='DUE'), [new, old])
        self.assertEqual(self.search(overdue='on'), [old])
        self.assertEqual(self.search(date_from=day - timedelta(days=6)), [new, bens])
        self.assertEqual(
            self.search(date_field='due_date', date_to=day - timedelta(days=7)), [old]
        )
        self.assertEqual(self.search(q='ana', payment_status='UNPAID', status='RECEIVED'), [old])
        self.assertEqual(self.search(q='ana', payment_status='PAID'), [])

    def test_bad_filter_values_do_not_crash(self):
        order = self.make_order()
        self.assertEqual(
            self.search(status='NOPE', date_from='x', sort='password', page='abc'), [order]
        )

    def test_results_are_paginated_and_keep_filters(self):
        for _ in range(21):
            self.make_order()
        response = self.client.get(reverse('order_list'), {'q': 'ana'})
        self.assertEqual(len(response.context['page'].object_list), 20)
        self.assertContains(response, 'q=ana&amp;page=2')
        self.assertEqual(len(self.search(q='ana', page=2)), 1)

    def test_quick_search_opens_an_exact_order_number(self):
        order = self.make_order()
        response = self.client.get(reverse('order_search'), {'q': order.order_number.lower()})
        self.assertRedirects(response, self.url('order_detail', order))
        response = self.client.get(reverse('order_search'), {'q': 'ana reyes'})
        self.assertRedirects(response, f'{reverse("order_list")}?q=ana+reyes')
