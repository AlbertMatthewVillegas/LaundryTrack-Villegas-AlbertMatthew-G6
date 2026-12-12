from datetime import timedelta

from django.apps import apps
from django.contrib import admin
from django.urls import reverse
from django.utils import timezone

from core.testing import ShopTestCase, User
from customers.models import Customer
from orders.models import Order, OrderItem
from payments.models import Payment

SHOP_APPS = ('accounts', 'customers', 'services', 'orders', 'payments')


def url(model, page, *args):
    return reverse(f'admin:{model._meta.label_lower.replace(".", "_")}_{page}', args=args)


def split_datetime(name, value):
    value = timezone.localtime(value)
    return {f'{name}_0': value.strftime('%Y-%m-%d'), f'{name}_1': value.strftime('%H:%M:%S')}


class AdminAccessTests(ShopTestCase):
    index = '/admin/'

    def test_admin_role_opens_it_without_the_django_staff_flag(self):
        self.assertFalse(self.admin.is_staff)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.index), 'LaundryTrack database')
        self.assertContains(self.client.get(reverse('admin_dashboard')), 'Database admin')

    def test_visitors_sign_in_on_the_shop_login_page(self):
        self.client.logout()
        response = self.client.get(self.index, follow=True)
        self.assertRedirects(response, f'{reverse("login")}?next=/admin/')
        self.admin.set_password('Owner!Safe2026')
        self.admin.save()
        response = self.client.post(
            response.request['PATH_INFO'] + '?' + response.request['QUERY_STRING'],
            {'username': 'owner', 'password': 'Owner!Safe2026', 'next': self.index},
        )
        self.assertRedirects(response, self.index)

    def test_everyone_else_is_refused(self):
        flagged = User.objects.create_user(
            'flagged', password='x', is_staff=True, role=User.Role.STAFF
        )
        for user in (self.staff, flagged, User.objects.create_user('visitor', password='x')):
            self.client.force_login(user)
            for page in (self.index, url(Customer, 'changelist'), url(Order, 'add')):
                with self.subTest(user=user.username, page=page):
                    self.assertEqual(self.client.get(page, follow=True).status_code, 403)
            self.client.post(
                url(Customer, 'delete', self.customer.pk), {'post': 'yes'}, follow=True
            )
            self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())
        self.assertNotContains(self.client.get(reverse('dashboard'), follow=True), 'Database admin')


class AdminEditingTests(ShopTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def save(self, path, data):
        response = self.client.post(path, data)
        errors = response.context and response.context['errors']
        self.assertEqual(response.status_code, 302, errors)

    def admin_order_data(self, order=None, items=(), **fields):
        order = order or Order(customer=self.customer, created_by=self.staff,
                               due_date=timezone.now() + timedelta(days=1))
        data = {
            'customer': order.customer_id, 'created_by': order.created_by_id,
            'status': order.status, 'claimed_by_name': '', 'remarks': '',
            'date_claimed_0': '', 'date_claimed_1': '',
            **split_datetime('date_received', order.date_received),
            **split_datetime('due_date', order.due_date),
            'items-TOTAL_FORMS': len(items),
            'items-INITIAL_FORMS': sum('order_item_id' in item for item in items),
        }
        for index, item in enumerate(items):
            item = {'service': self.fold.pk, 'description': 'shirts', 'order': order.pk or '', **item}
            data.update({f'items-{index}-{name}': value for name, value in item.items()})
        return {**data, **fields}

    def payment_data(self, order, amount):
        return {
            'order': order.pk, 'amount_paid': amount, 'payment_method': 'CASH',
            'received_by': self.staff.pk, 'reference_number': '', 'remarks': '',
            **split_datetime('payment_date', timezone.now()),
        }

    def test_every_table_can_be_listed_added_to_changed_and_deleted_from(self):
        self.pay(self.make_order(), '10.00')
        self.admin.refresh_from_db()
        apps.get_model('accounts.UserProfile').objects.create(user=self.staff)
        for label in SHOP_APPS:
            for model in apps.get_app_config(label).get_models():
                if model is OrderItem:  # Edited inside its order.
                    continue
                with self.subTest(table=model._meta.label):
                    self.assertIn(model, admin.site._registry)
                    record = model.objects.first()
                    for path in (
                        url(model, 'changelist') + '?q=a',
                        url(model, 'add'),
                        url(model, 'change', record.pk),
                        url(model, 'history', record.pk),
                    ):
                        self.assertEqual(self.client.get(path).status_code, 200, path)
                    page = self.client.get(url(model, 'change', record.pk))
                    self.assertTrue(page.context['has_change_permission'])

    def test_customer_is_added_changed_and_deleted(self):
        data = {'first_name': 'Ben', 'last_name': 'Cruz', 'contact_number': '1'}
        self.save(url(Customer, 'add'), data)
        customer = Customer.objects.get(first_name='Ben')
        self.save(url(Customer, 'change', customer.pk), {**data, 'last_name': 'Lim'})
        customer.refresh_from_db()
        self.assertEqual(customer.last_name, 'Lim')
        self.save(url(Customer, 'delete', customer.pk), {'post': 'yes'})
        self.assertFalse(Customer.objects.filter(pk=customer.pk).exists())

    def test_new_order_gets_a_number_total_and_history(self):
        self.save(url(Order, 'add'), self.admin_order_data(items=[{'weight': '2.00'}]))
        order = Order.objects.get()
        self.assertTrue(order.order_number.startswith('LT-'))
        self.assertEqual(str(order.total_amount), '70.00')
        self.assertEqual(order.status_history.get().changed_by, self.admin)

    def test_editing_and_removing_items_updates_the_total(self):
        order = self.make_order()
        self.fold.price_per_kg = '50.00'
        self.fold.save()
        item = {'order_item_id': order.items.get().pk}
        path = url(Order, 'change', order.pk)
        self.save(path, self.admin_order_data(order, [{**item, 'weight': '3.00'}]))
        order.refresh_from_db()
        self.assertEqual(str(order.total_amount), '105.00')  # Keeps the agreed price.
        self.save(path, self.admin_order_data(order, [{**item, 'weight': '3.00', 'DELETE': 'on'}]))
        order.refresh_from_db()
        self.assertEqual(str(order.total_amount), '0.00')

    def test_status_change_is_logged_and_a_claimed_order_can_be_reopened(self):
        order = self.make_order()
        path = url(Order, 'change', order.pk)
        self.save(path, self.admin_order_data(order, status='CLAIMED', claimed_by_name='Ana'))
        order.refresh_from_db()
        self.assertIsNotNone(order.date_claimed)
        self.save(path, self.admin_order_data(order, status='WASHING', claimed_by_name='Ana'))
        order.refresh_from_db()
        self.assertEqual((order.date_claimed, order.claimed_by_name), (None, ''))
        self.assertEqual(
            list(order.status_history.values_list('old_status', 'new_status')),
            [(None, 'RECEIVED'), ('RECEIVED', 'CLAIMED'), ('CLAIMED', 'WASHING')],
        )

    def test_payment_changes_update_the_order(self):
        order = self.make_order()
        self.save(url(Payment, 'add'), self.payment_data(order, '70.00'))
        payment = Payment.objects.get()
        path = url(Payment, 'change', payment.pk)
        for amount, status in (('30.00', 'PARTIAL'), ('70.00', 'PAID')):
            self.save(path, self.payment_data(order, amount))
            order.refresh_from_db()
            self.assertEqual(order.payment_status, status)
        self.client.post(url(Payment, 'changelist'), {
            'action': 'delete_selected', '_selected_action': payment.pk, 'post': 'yes',
        })
        order.refresh_from_db()
        self.assertEqual(order.payment_status, 'UNPAID')

    def test_moving_a_payment_updates_both_orders(self):
        wrong, right, small = self.make_order(), self.make_order(), self.make_order(weight='1.00')
        payment = self.pay(wrong, '70.00')
        path = url(Payment, 'change', payment.pk)
        response = self.client.post(path, self.payment_data(small, '70.00'))
        self.assertContains(response, 'Payment cannot exceed the remaining balance.')
        self.save(path, self.payment_data(right, '70.00'))
        wrong.refresh_from_db()
        right.refresh_from_db()
        self.assertEqual((wrong.payment_status, right.payment_status), ('UNPAID', 'PAID'))

    def test_order_with_payments_is_kept(self):
        order = self.make_order()
        self.pay(order, '10.00')
        self.client.post(url(Order, 'delete', order.pk), {'post': 'yes'})
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())


class AdminAccountTests(ShopTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def user_data(self, user, **fields):
        return {
            'username': user.username, 'is_active': 'on',
            **split_datetime('date_joined', user.date_joined),
            'last_login_0': '', 'last_login_1': '', **fields,
        }

    def test_admin_changes_a_role_but_cannot_make_a_superuser(self):
        self.client.post(
            url(User, 'change', self.staff.pk),
            self.user_data(self.staff, role='ADMIN', is_superuser='on'),
        )
        self.staff.refresh_from_db()
        self.assertEqual((self.staff.role, self.staff.is_superuser), ('ADMIN', False))

    def test_admin_cannot_remove_their_own_access(self):
        data = self.user_data(self.admin, role='STAFF', first_name='Olive')
        del data['is_active']
        self.client.post(url(User, 'change', self.admin.pk), data)
        self.client.post(url(User, 'delete', self.admin.pk), {'post': 'yes'})
        self.admin.refresh_from_db()
        self.assertEqual(
            (self.admin.first_name, self.admin.role, self.admin.is_active),
            ('Olive', 'ADMIN', True),
        )

    def test_only_a_superuser_can_manage_a_superuser(self):
        root = User.objects.create_superuser('root', password='x')
        for path in (
            url(User, 'change', root.pk),
            url(User, 'delete', root.pk),
            reverse('admin:auth_user_password_change', args=[root.pk]),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path, {'post': 'yes'}).status_code, 403)
        self.client.post(url(User, 'changelist'), {
            'action': 'delete_selected', '_selected_action': root.pk, 'post': 'yes',
        })
        self.assertTrue(User.objects.filter(pk=root.pk).exists())
