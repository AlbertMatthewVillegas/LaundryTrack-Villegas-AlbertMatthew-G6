from datetime import timedelta

from django.apps import apps
from django.contrib.admin.models import LogEntry
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from core.testing import ShopTestCase, User
from customers.models import Customer
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment
from services.models import ServiceType

from .tables import TABLES

SHOP_APPS = ('accounts', 'customers', 'services', 'orders', 'payments')
INDEX = '/admin/'


def url(page, *args):
    return reverse(f'admin:record_{page}', args=args)


def typed(value):
    return timezone.localtime(value).strftime('%Y-%m-%dT%H:%M:%S')


class AdminTestCase(ShopTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def save(self, path, data):
        response = self.client.post(path, data)
        errors = response.context and (
            response.context['form'].errors, getattr(response.context['formset'], 'errors', None)
        )
        self.assertEqual(response.status_code, 302, errors)

    def order_record(self, order=None, items=(), **fields):
        order = order or Order(
            customer=self.customer, created_by=self.staff,
            due_date=timezone.now() + timedelta(days=1),
        )
        saved = list(order.items.all()) if order.pk else []
        items = items or [{} for _ in saved]
        lines = []
        for index, item in enumerate(items):
            line = {'service': self.fold.pk, 'weight': '2.00', **item}
            if index < len(saved):
                line['order_item_id'] = saved[index].pk
            lines.append(line)
        data = self.order_data(lines, initial=len(saved))
        return {
            **data, 'customer': order.customer_id, 'created_by': order.created_by_id,
            'status': order.status, 'date_received': typed(order.date_received),
            'due_date': typed(order.due_date), 'date_claimed': '', 'claimed_by_name': '',
            **fields,
        }

    def payment_record(self, order, amount):
        return {
            'order': order.pk, 'amount_paid': amount, 'payment_method': 'CASH',
            'received_by': self.staff.pk, 'payment_date': typed(timezone.now()),
        }

    def user_record(self, user, **fields):
        return {'username': user.username, 'is_active': 'on', **fields}


class AccessTests(AdminTestCase):
    def pages(self):
        order = self.make_order()
        return (
            INDEX, url('list', 'customers'), url('add', 'customers'),
            url('change', 'orders', order.pk), url('delete', 'customers', self.customer.pk),
        )

    def test_admin_role_opens_it_without_the_django_staff_flag(self):
        self.assertFalse(self.admin.is_staff)
        for page in self.pages():
            with self.subTest(page=page):
                response = self.client.get(page)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'core/base.html')
        self.assertContains(self.client.get(reverse('admin_dashboard')), 'Database admin')

    def test_visitors_are_sent_to_the_login_page(self):
        pages = self.pages()
        self.client.logout()
        for page in pages:
            with self.subTest(page=page):
                self.assertRedirects(self.client.get(page), f'{reverse("login")}?next={page}')

    def test_everyone_else_is_refused(self):
        flagged = User.objects.create_user(
            'flagged', password='x', is_staff=True, role=User.Role.STAFF
        )
        pages = self.pages()
        for user in (self.staff, flagged, User.objects.create_user('visitor', password='x')):
            self.client.force_login(user)
            for page in pages:
                with self.subTest(user=user.username, page=page):
                    self.assertEqual(self.client.get(page).status_code, 403)
                    self.assertEqual(self.client.post(page).status_code, 403)
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())

    def test_unknown_tables_and_records_are_not_found(self):
        for page in (url('list', 'sessions'), url('change', 'orders', 999),
                     url('delete', 'orders', 999)):
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 404)


class ListTests(AdminTestCase):
    def test_every_table_can_be_listed_searched_sorted_and_opened(self):
        self.pay(self.make_order(), '10.00')
        UserProfile.objects.create(user=self.staff)
        shown = {table.model for table in TABLES.values()} | {OrderItem}  # Edited in its order.
        for label in SHOP_APPS:
            self.assertLessEqual(set(apps.get_app_config(label).get_models()), shown)
        self.assertContains(self.client.get(INDEX), 'Order status history')
        for table in TABLES.values():
            record = table.model.objects.first()
            paths = [url('list', table.slug), url('list', table.slug) + '?q=a+b',
                     url('add', table.slug), url('change', table.slug, record.pk)]
            paths += [f'{paths[0]}?sort={sign}{name}' for name in table.columns
                      for sign in ('', '-')]
            for path in paths:
                with self.subTest(path=path):
                    self.assertEqual(self.client.get(path).status_code, 200)

    def test_the_menu_marks_only_the_database_admin(self):
        for slug in TABLES:
            with self.subTest(table=slug):
                self.assertContains(
                    self.client.get(url('list', slug)), 'aria-current="page"', count=1
                )

    def names(self, slug, query):
        response = self.client.get(url('list', slug) + query)
        return [str(row['record']) for row in response.context['rows']]

    def test_search_filters_and_sorting_narrow_the_list(self):
        User.objects.create_user('visitor', password='x')
        self.assertEqual(self.names('users', '?role=STAFF'), ['counter'])
        self.assertEqual(self.names('users', '?role=none'), ['visitor'])
        self.assertEqual(self.names('users', '?q=own&role=STAFF'), [])
        self.assertEqual(self.names('customers', '?q=09171234567'), ['Ana Reyes'])
        self.assertEqual(self.names('services', '?sort=price_per_kg'), ['Dry Only', 'Wash and Fold'])
        self.assertEqual(
            self.names('services', '?sort=-price_per_kg'), ['Wash and Fold', 'Dry Only']
        )

    def test_invalid_filters_and_sorting_are_ignored(self):
        self.assertEqual(len(self.names('users', '?role=BOSS&sort=password&page=x')), 2)


class EditingTests(AdminTestCase):
    def test_customer_is_added_changed_and_deleted_with_a_log(self):
        data = {'first_name': 'Ben', 'last_name': 'Cruz', 'contact_number': '0917 555 0100'}
        self.save(url('add', 'customers'), data)
        customer = Customer.objects.get(first_name='Ben')
        self.save(url('change', 'customers', customer.pk), {**data, 'last_name': 'Lim'})
        customer.refresh_from_db()
        self.assertEqual(customer.last_name, 'Lim')
        page = self.client.get(url('change', 'customers', customer.pk))
        self.assertContains(page, 'Changes made here')
        self.client.post(url('delete', 'customers', customer.pk))
        self.assertFalse(Customer.objects.filter(pk=customer.pk).exists())
        self.assertEqual(
            list(LogEntry.objects.order_by('pk').values_list('action_flag', 'change_message')),
            [(1, ''), (2, 'Last name'), (3, '')],
        )
        self.assertContains(self.client.get(INDEX), 'Ben Lim')

    def test_invalid_records_are_not_saved(self):
        response = self.client.post(
            url('change', 'customers', self.customer.pk), {'first_name': '', 'contact_number': 'x'}
        )
        self.assertContains(response, 'The record was not saved.')
        self.assertContains(response, 'Edit Ana Reyes')
        self.assertContains(response, 'Enter a contact number with at least 7 digits.')
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, 'Ana')
        self.assertFalse(LogEntry.objects.exists())

    def test_opening_a_page_does_not_delete_anything(self):
        self.assertContains(self.client.get(url('delete', 'customers', self.customer.pk)), 'Delete')
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())

    def test_service_is_changed_and_retired(self):
        self.save(url('change', 'services', self.fold.pk),
                  {'name': 'Wash and Fold', 'price_per_kg': '40.00'})
        self.fold.refresh_from_db()
        self.assertEqual((str(self.fold.price_per_kg), self.fold.is_active), ('40.00', False))

    def test_profile_and_status_history_are_added(self):
        self.save(url('add', 'user-profiles'), {'user': self.staff.pk, 'contact_number': '1'})
        self.assertEqual(self.staff.profile.contact_number, '1')
        order = self.make_order()
        self.save(url('add', 'status-history'), {
            'order': order.pk, 'new_status': 'WASHING', 'changed_by': self.staff.pk,
        })
        entry = OrderStatusHistory.objects.get(new_status='WASHING')
        self.client.post(url('delete', 'status-history', entry.pk))
        self.assertEqual(order.status_history.count(), 1)

    def test_records_in_use_are_kept(self):
        order = self.make_order()
        self.pay(order, '10.00')
        for slug, record, users in (
            ('customers', self.customer, '1 order still uses it'),
            ('services', self.fold, '1 order item still uses it'),
            ('orders', order, '1 payment still uses it'),
        ):
            with self.subTest(table=slug):
                response = self.client.post(url('delete', slug, record.pk))
                self.assertContains(response, users, status_code=409)
                self.assertTrue(type(record).objects.filter(pk=record.pk).exists())


class OrderTests(AdminTestCase):
    def test_new_order_gets_a_number_total_and_history(self):
        self.save(url('add', 'orders'), self.order_record(items=[{'weight': '2.00'}]))
        order = Order.objects.get()
        self.assertTrue(order.order_number.startswith('LT-'))
        self.assertEqual(str(order.total_amount), '70.00')
        entry = order.status_history.get()
        self.assertEqual((entry.old_status, entry.changed_by), (None, self.admin))

    def test_editing_items_updates_the_total_at_the_agreed_price(self):
        order = self.make_order()
        ServiceType.objects.filter(pk=self.fold.pk).update(price_per_kg='50.00')
        path = url('change', 'orders', order.pk)
        self.save(path, self.order_record(order, [{'weight': '3.00'}, {'weight': '1.00'}]))
        order.refresh_from_db()
        self.assertEqual(str(order.total_amount), '140.00')
        self.assertEqual(LogEntry.objects.get().change_message, 'Items')
        self.save(path, self.order_record(order, [{'weight': '3.00', 'DELETE': 'on'}, {'weight': '1.00'}]))
        order.refresh_from_db()
        self.assertEqual(str(order.total_amount), '35.00')

    def test_total_cannot_drop_below_the_amount_paid(self):
        order = self.make_order()
        self.pay(order, '70.00')
        response = self.client.post(
            url('change', 'orders', order.pk), self.order_record(order, [{'weight': '1.00'}])
        )
        self.assertContains(response, 'already paid')

    def test_due_date_must_follow_the_received_date(self):
        data = self.order_record(items=[{}], due_date='2020-01-01T00:00:00')
        self.assertContains(
            self.client.post(url('add', 'orders'), data),
            'The due date must be after the order is received.',
        )

    def test_status_change_is_logged_and_a_claimed_order_can_be_reopened(self):
        order = self.make_order()
        path = url('change', 'orders', order.pk)
        self.save(path, self.order_record(order, status='CLAIMED', claimed_by_name='Ana'))
        order.refresh_from_db()
        self.assertIsNotNone(order.date_claimed)
        self.assertEqual(order.claimed_by_name, 'Ana')
        self.save(path, self.order_record(order, status='WASHING', claimed_by_name='Ana'))
        order.refresh_from_db()
        self.assertEqual((order.date_claimed, order.claimed_by_name), (None, ''))
        self.assertEqual(
            list(order.status_history.values_list('old_status', 'new_status')),
            [(None, 'RECEIVED'), ('RECEIVED', 'CLAIMED'), ('CLAIMED', 'WASHING')],
        )

    def test_deleting_an_order_names_what_goes_with_it(self):
        order = self.make_order()
        path = url('delete', 'orders', order.pk)
        self.assertContains(self.client.get(path), '1 order item')
        self.client.post(path)
        self.assertFalse(OrderItem.objects.exists())


class PaymentTests(AdminTestCase):
    def test_payment_changes_update_the_order(self):
        order = self.make_order()
        self.save(url('add', 'payments'), self.payment_record(order, '70.00'))
        payment = Payment.objects.get()
        for amount, status in (('30.00', 'PARTIAL'), ('70.00', 'PAID')):
            self.save(url('change', 'payments', payment.pk), self.payment_record(order, amount))
            order.refresh_from_db()
            self.assertEqual(order.payment_status, status)
        self.client.post(url('delete', 'payments', payment.pk))
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'UNPAID')

    def test_moving_a_payment_updates_both_orders(self):
        wrong, right, small = self.make_order(), self.make_order(), self.make_order(weight='1.00')
        path = url('change', 'payments', self.pay(wrong, '70.00').pk)
        self.assertContains(
            self.client.post(path, self.payment_record(small, '70.00')),
            'Payment cannot exceed the remaining balance.',
        )
        self.save(path, self.payment_record(right, '70.00'))
        wrong.refresh_from_db()
        right.refresh_from_db()
        self.assertEqual((wrong.payment_status, right.payment_status), ('UNPAID', 'PAID'))


class AccountTests(AdminTestCase):
    def test_new_user_can_sign_in(self):
        self.save(url('add', 'users'), {
            'username': 'nina', 'role': 'STAFF',
            'password1': 'Counter!Safe2026', 'password2': 'Counter!Safe2026',
        })
        self.assertTrue(
            self.client_class().login(username='nina', password='Counter!Safe2026')
        )

    def test_admin_changes_a_role_but_cannot_make_a_superuser(self):
        self.save(url('change', 'users', self.staff.pk),
                  self.user_record(self.staff, role='ADMIN', is_superuser='on'))
        self.staff.refresh_from_db()
        self.assertEqual((self.staff.role, self.staff.is_superuser), ('ADMIN', False))

    def test_admin_cannot_remove_their_own_access(self):
        self.save(url('change', 'users', self.admin.pk),
                  {'username': 'owner', 'first_name': 'Olive', 'role': 'STAFF'})
        response = self.client.post(url('delete', 'users', self.admin.pk))
        self.assertEqual(response.status_code, 403)
        self.admin.refresh_from_db()
        self.assertEqual(
            (self.admin.first_name, self.admin.role, self.admin.is_active),
            ('Olive', 'ADMIN', True),
        )

    def test_only_a_superuser_can_manage_a_superuser(self):
        root = User.objects.create_superuser('root', password='x')
        for page in ('change', 'delete'):
            with self.subTest(page=page):
                self.assertEqual(self.client.post(url(page, 'users', root.pk)).status_code, 403)
        self.client.force_login(root)
        self.save(url('change', 'users', self.staff.pk),
                  self.user_record(self.staff, role='', is_superuser='on'))
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.is_superuser)
