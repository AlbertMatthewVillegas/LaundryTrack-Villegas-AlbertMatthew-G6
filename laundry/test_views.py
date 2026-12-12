import csv
import io
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Customer, Order, OrderItem, OrderStatusHistory, Payment, ServiceType

User = get_user_model()
Status = Order.Status
PaymentStatus = Order.PaymentStatus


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
        order.log_creation(self.staff)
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


class AccessTests(ShopTestCase):
    staff_pages = ('customer_list', 'customer_create', 'service_list', 'order_list',
                   'order_create', 'unpaid_orders', 'order_search')
    admin_pages = ('service_create', 'daily_sales_report', 'monthly_sales_report',
                   'unpaid_orders_report', 'unclaimed_orders_report', 'workload_report',
                   'staff_account_list', 'staff_account_create')

    def test_every_shop_page_requires_login(self):
        self.client.logout()
        for name in self.staff_pages + self.admin_pages:
            with self.subTest(page=name):
                url = reverse(name)
                self.assertRedirects(self.client.get(url), f'{reverse("login")}?next={url}')

    def test_accounts_without_a_role_cannot_open_shop_pages(self):
        self.client.force_login(User.objects.create_user('visitor', password='x'))
        for name in self.staff_pages + self.admin_pages:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_staff_are_blocked_from_admin_pages(self):
        for name in self.admin_pages:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        for name in ('service_update', 'service_deactivate', 'service_activate'):
            with self.subTest(page=name):
                url = reverse(name, args=[self.fold.pk])
                self.assertEqual(self.client.post(url).status_code, 403)
        self.fold.refresh_from_db()
        self.assertTrue(self.fold.is_active)

    def test_admin_can_open_every_page(self):
        self.client.force_login(self.admin)
        order = self.make_order()
        for name in set(self.staff_pages + self.admin_pages) - {'order_search'}:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        for name in ('order_detail', 'order_update', 'order_receipt', 'order_claim', 'order_delete'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(self.url(name, order)).status_code, 200)

    def test_state_changing_urls_reject_get(self):
        order = self.make_order()
        for name in ('order_update_status', 'payment_create'):
            self.assertEqual(self.client.get(self.url(name, order)).status_code, 405)


class CustomerTests(ShopTestCase):
    def test_staff_can_add_edit_and_delete_a_customer(self):
        data = {'first_name': 'Ben', 'last_name': 'Cruz', 'contact_number': '0918 000 1111'}
        self.client.post(reverse('customer_create'), data)
        customer = Customer.objects.get(last_name='Cruz')

        url = reverse('customer_update', args=[customer.pk])
        self.client.post(url, {**data, 'notes': 'No bleach'})
        customer.refresh_from_db()
        self.assertEqual(customer.notes, 'No bleach')

        self.client.post(reverse('customer_delete', args=[customer.pk]))
        self.assertFalse(Customer.objects.filter(pk=customer.pk).exists())

    def test_name_and_valid_contact_number_are_required(self):
        response = self.client.post(
            reverse('customer_create'), {'first_name': 'Ben', 'contact_number': 'abc'}
        )
        self.assertContains(response, 'This field is required.')
        self.assertContains(response, 'at least 7 digits')

    def test_adding_a_customer_during_an_order_returns_to_the_order(self):
        response = self.client.post(
            f'{reverse("customer_create")}?then=order',
            {'first_name': 'Ben', 'last_name': 'Cruz', 'contact_number': '0918 000 1111'},
            follow=True,
        )
        customer = Customer.objects.get(last_name='Cruz')
        self.assertContains(response, f'<option value="{customer.pk}" selected>')

    def test_search_by_name_or_number(self):
        Customer.objects.create(first_name='Ben', last_name='Cruz', contact_number='0918 000 1111')
        for query, found in (
            ('ana reyes', True), ('REY', True), ('09171234567', True), ('0917-123', True),
            ('ana cruz', False), ('999', False),
        ):
            with self.subTest(query=query):
                names = [str(c) for c in Customer.objects.search(query)]
                self.assertEqual(names, ['Ana Reyes'] if found else [])
        response = self.client.get(reverse('customer_list'), {'q': 'cruz'})
        self.assertContains(response, 'Cruz, Ben')
        self.assertNotContains(response, 'Reyes, Ana')

    def test_detail_shows_history_and_unpaid_orders(self):
        paid, unpaid = self.make_order(), self.make_order()
        self.pay(paid, '70.00')
        self.pay(unpaid, '30.00')
        response = self.client.get(reverse('customer_detail', args=[self.customer.pk]))
        self.assertCountEqual(response.context['page'].object_list, [paid, unpaid])
        self.assertEqual(response.context['unpaid_orders'], [unpaid])
        self.assertContains(response, '₱40.00 owed')

    def test_customer_with_orders_cannot_be_deleted(self):
        self.make_order()
        response = self.client.post(reverse('customer_delete', args=[self.customer.pk]))
        self.assertContains(response, 'cannot be deleted', status_code=409)
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())


class ServiceTests(ShopTestCase):
    def test_admin_can_add_edit_and_deactivate(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('service_create'), {
            'name': 'Wash Only', 'price_per_kg': '25.00', 'minimum_weight': '3.00',
        })
        service = ServiceType.objects.get(name='Wash Only')
        self.assertTrue(service.is_active)
        self.assertEqual(service.minimum_weight, Decimal('3.00'))

        self.client.post(
            reverse('service_update', args=[service.pk]),
            {'name': 'Wash Only', 'price_per_kg': '27.50'},
        )
        service.refresh_from_db()
        self.assertEqual(service.price_per_kg, Decimal('27.50'))

        self.client.post(reverse('service_deactivate', args=[service.pk]))
        service.refresh_from_db()
        self.assertFalse(service.is_active)
        self.client.post(reverse('service_activate', args=[service.pk]))
        service.refresh_from_db()
        self.assertTrue(service.is_active)

    def test_negative_price_and_duplicate_name_are_rejected(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('service_create'), {'name': 'dry only', 'price_per_kg': '-1'}
        )
        self.assertContains(response, 'already exists')
        self.assertContains(response, 'greater than or equal to 0')

    def test_staff_see_active_services_without_controls(self):
        ServiceType.objects.create(name='Old Service', price_per_kg='1', is_active=False)
        response = self.client.get(reverse('service_list'))
        self.assertContains(response, 'Wash and Fold')
        self.assertNotContains(response, 'Old Service')
        self.assertNotContains(response, 'Deactivate')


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
        order.claim(self.staff, 'Ana')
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
        order.claim(self.staff, 'Ana')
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
            order.change_status(Status.WASHING, self.staff)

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
        done.claim(self.staff, 'Ana')
        self.assertEqual(list(Order.objects.overdue()), [late])
        self.assertEqual([o.is_overdue for o in (late, done, current)], [True, False, False])
        self.assertContains(self.client.get(self.url('order_detail', late)), 'badge overdue')
        self.assertNotContains(self.client.get(self.url('order_detail', done)), 'badge overdue')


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
        new.change_status(Status.WASHING, self.staff)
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


class ReportTests(ShopTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def at(self, year, month, day, hour=12):
        return timezone.make_aware(datetime(year, month, day, hour))

    def report(self, name, **params):
        return self.client.get(reverse(name), params).context

    def export(self, name, **params):
        response = self.client.get(reverse(name), {**params, 'export': 'csv'})
        self.assertIn('attachment', response['Content-Disposition'])
        return list(csv.reader(io.StringIO(response.content.decode('utf-8-sig'))))

    def test_daily_sales(self):
        first = self.make_order('2.00', received=self.at(2026, 3, 1))
        self.make_order('3.00', received=self.at(2026, 3, 1))
        # 1:00 AM in Manila is still the previous day in UTC.
        self.pay(first, '20.00', self.at(2026, 3, 1, 1))
        self.pay(first, '10.00', self.at(2026, 3, 1, 23))
        self.pay(first, '5.00', self.at(2026, 3, 2))
        dates = {'date_from': '2026-03-01', 'date_to': '2026-03-02'}
        context = self.report('daily_sales_report', **dates)
        later, day = context['rows']
        self.assertEqual((day['payments'], day['orders'], day['weight']),
                         (Decimal('30.00'), 2, Decimal('5.00')))
        self.assertEqual((later['payments'], later['orders']), (Decimal('5.00'), 0))
        self.assertEqual(context['totals']['payments'], Decimal('35.00'))
        self.assertEqual(self.export('daily_sales_report', **dates)[2],
                         ['2026-03-01', '30.00', '2', '5.00'])
        only = self.report('daily_sales_report', date_from='2026-03-02', date_to='2026-03-02')
        self.assertEqual(len(only['rows']), 1)

    def test_monthly_sales_breakdown_adds_up_to_payments(self):
        order = self.make_order('1.00', received=self.at(2026, 3, 31))  # 35.00
        OrderItem.objects.create(
            order=order, service=self.dry, description='towels', weight='1.00'  # 20.00
        )
        self.pay(order, '10.00', self.at(2026, 3, 31, 1))
        self.pay(order, '45.00', self.at(2026, 4, 1, 1))
        dates = {'date_from': '2026-03-01', 'date_to': '2026-04-30'}
        april, march = self.report('monthly_sales_report', **dates)['rows']
        self.assertEqual((march['month'].month, march['payments'], march['orders'], march['weight']),
                         (3, Decimal('10.00'), 1, Decimal('2.00')))
        self.assertEqual((april['month'].month, april['payments'], april['orders']),
                         (4, Decimal('45.00'), 0))
        self.assertEqual(
            [(s['name'], s['payments'], s['orders']) for s in march['services']],
            [('Wash and Fold', Decimal('6.36'), 1), ('Dry Only', Decimal('3.64'), 1)],
        )
        for month in (march, april):
            self.assertEqual(sum(s['payments'] for s in month['services']), month['payments'])
        self.assertEqual(self.export('monthly_sales_report', **dates)[1],
                         ['2026-04', 'All services', '45.00', '0', '0.00'])

    def test_unpaid_report(self):
        paid, partial = self.make_order(), self.make_order()
        self.pay(paid, '70.00')
        self.pay(partial, '15.00')
        self.pay(partial, '5.00')
        context = self.report('unpaid_orders_report')
        self.assertEqual([(o.pk, o.balance) for o in context['orders']],
                         [(partial.pk, Decimal('50.00'))])
        self.assertEqual(context['total'], Decimal('50.00'))
        self.assertEqual(self.export('unpaid_orders_report')[1][-1], '50.00')
        self.assertFalse(self.report('unpaid_orders_report', date_to='2020-01-01')['orders'])

    def test_unclaimed_report_counts_days_since_ready(self):
        ready, claimed = self.make_order(), self.make_order()
        self.make_order()
        for order in (ready, claimed):
            order.change_status(Status.READY_FOR_PICKUP, self.staff)
        claimed.claim(self.staff, 'Ana')
        ready.status_history.filter(new_status=Status.READY_FOR_PICKUP).update(
            changed_at=timezone.now() - timedelta(days=4)
        )
        orders = self.report('unclaimed_orders_report')['orders']
        self.assertEqual([(o.pk, o.days_waiting) for o in orders], [(ready.pk, 4)])
        self.assertEqual(self.export('unclaimed_orders_report')[1][4], '4')

    def test_workload_report(self):
        late = self.make_order(due=timezone.now() - timedelta(days=2))
        self.make_order().change_status(Status.DRYING, self.staff)
        context = self.report('workload_report')
        counts = {row['value']: row['count'] for row in context['statuses']}
        self.assertEqual(counts, {**dict.fromkeys(Status.values, 0), 'RECEIVED': 1, 'DRYING': 1})
        self.assertEqual(context['overdue'], [late])
        self.assertEqual(self.export('workload_report')[-1], ['Overdue', '1'])

    def test_reversed_dates_show_an_error(self):
        response = self.client.get(
            reverse('daily_sales_report'), {'date_from': '2026-03-02', 'date_to': '2026-03-01'}
        )
        self.assertContains(response, 'The end date is before the start date.')

    def test_csv_text_cannot_run_as_a_formula(self):
        bad = Customer.objects.create(first_name='=1+1', last_name='X', contact_number='5550100')
        self.make_order(customer=bad)
        self.assertEqual(self.export('unpaid_orders_report')[1][1], "'=1+1 X")
