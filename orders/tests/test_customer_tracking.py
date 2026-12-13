from unittest.mock import patch

from django.core import mail
from django.test import override_settings
from django.urls import reverse

from core.testing import ShopTestCase, User
from customers.models import Customer
from orders.models import Order
from orders.services import change_status, claim_order

READY = Order.Status.READY_FOR_PICKUP


class CustomerAccountTestCase(ShopTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.ana = User.objects.create_user('ana', 'ana@example.com', 'x')
        cls.other = Customer.objects.create(
            first_name='Ben', last_name='Cruz', contact_number='0918 000 1111'
        )

    def link(self):
        self.customer.user = self.ana
        self.customer.save()


class AccountLinkTests(CustomerAccountTestCase):
    def post_link(self, customer, username):
        url = reverse('customer_account_link', args=[customer.pk])
        return self.client.post(url, {'user': username})

    def test_staff_link_and_unlink_an_account(self):
        page = reverse('customer_detail', args=[self.customer.pk])
        self.assertRedirects(self.post_link(self.customer, 'ana'), page)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.user, self.ana)
        self.assertContains(self.client.get(page), 'Unlink account')

        self.client.post(reverse('customer_account_unlink', args=[self.customer.pk]))
        self.customer.refresh_from_db()
        self.assertIsNone(self.customer.user)

    def test_only_an_unlinked_active_customer_account_can_be_linked(self):
        User.objects.create_user('gone', password='x', is_active=False)
        User.objects.create_superuser('root', password='x', role=None)
        for username in ('', 'nobody', 'counter', 'owner', 'root', 'gone', str(self.ana.pk)):
            with self.subTest(username=username):
                self.assertEqual(self.post_link(self.customer, username).status_code, 400)
        self.link()
        self.assertContains(
            self.post_link(self.other, 'ana'), 'already linked to another', status_code=400
        )
        self.assertFalse(Customer.objects.filter(user__isnull=False).exclude(user=self.ana).exists())

    def test_a_linked_account_is_not_silently_replaced(self):
        self.link()
        User.objects.create_user('ben', password='x')
        self.post_link(self.customer, 'ben')
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.user, self.ana)

    def test_customers_cannot_link_themselves(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.post_link(self.customer, 'ana').status_code, 403)
        url = reverse('customer_account_unlink', args=[self.customer.pk])
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_deleting_the_account_keeps_the_customer_and_orders(self):
        self.link()
        order = self.make_order()
        self.ana.delete()
        order.refresh_from_db()
        self.assertIsNone(order.customer.user)


class TrackingTests(CustomerAccountTestCase):
    def setUp(self):
        self.client.force_login(self.ana)

    def test_an_unlinked_account_is_told_how_to_link(self):
        self.make_order()
        response = self.client.get(reverse('customer_dashboard'))
        self.assertContains(response, 'not linked to your orders yet')
        self.assertNotContains(response, 'LT-')

    def test_dashboard_lists_only_their_own_orders(self):
        self.link()
        mine, done = self.make_order(), self.make_order()
        claim_order(done, self.staff, 'Ana Reyes')
        theirs = self.make_order(customer=self.other)
        response = self.client.get(reverse('customer_dashboard'))
        self.assertEqual(list(response.context['open_orders']), [mine])
        self.assertEqual(list(response.context['past_page']), [done])
        self.assertNotContains(response, theirs.order_number)

    def test_order_page_shows_progress_and_balance_without_staff_details(self):
        self.link()
        order = self.make_order()
        self.pay(order, '30.00')
        order.remarks = 'Internal note'
        order.save()
        change_status(order, 'WASHING', self.staff, 'Machine 2')
        response = self.client.get(self.url('my_order_detail', order))
        for text in ('Washing', '₱70.00', '₱40.00'):
            self.assertContains(response, text)
        for text in ('Internal note', 'Machine 2', 'counter', 'Record payment', 'Update status'):
            self.assertNotContains(response, text)

    def test_other_orders_are_not_found_and_shop_pages_stay_closed(self):
        theirs = self.make_order(customer=self.other)
        unlinked = self.make_order()
        self.assertEqual(self.client.get(self.url('my_order_detail', unlinked)).status_code, 404)
        self.link()
        self.assertEqual(self.client.get(self.url('my_order_detail', theirs)).status_code, 404)
        self.assertEqual(self.client.get(self.url('order_detail', unlinked)).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url('my_order_detail', unlinked)).status_code, 302)


class PickupNoticeTests(CustomerAccountTestCase):
    def make_ready(self, order):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                self.url('order_update_status', order), {'status': READY}, follow=True
            )

    def test_notice_and_email_when_ready_and_notice_clears_when_claimed(self):
        self.link()
        order = self.make_order()
        self.assertContains(self.make_ready(order), 'now has a pickup notice')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['ana@example.com'])
        self.assertIn(order.order_number, mail.outbox[0].subject)
        self.assertIn('₱70.00', mail.outbox[0].body)

        self.client.force_login(self.ana)
        response = self.client.get(reverse('customer_dashboard'))
        self.assertContains(response, 'Your laundry is ready for pickup')
        self.assertContains(response, '1 ready for pickup')

        order.refresh_from_db()
        claim_order(order, self.staff, 'Ana Reyes')
        response = self.client.get(reverse('customer_dashboard'))
        self.assertNotContains(response, 'ready for pickup')

    def test_other_status_changes_send_nothing(self):
        self.link()
        with self.captureOnCommitCallbacks(execute=True):
            change_status(self.make_order(), 'WASHING', self.staff)
        self.assertEqual(mail.outbox, [])

    def test_staff_are_told_to_contact_a_customer_without_an_account(self):
        self.assertContains(self.make_ready(self.make_order()), 'Contact them at 0917-123-4567')
        self.assertEqual(mail.outbox, [])

    def test_mail_problems_do_not_stop_the_status_change(self):
        self.link()
        order = self.make_order()
        with patch('orders.notifications.send_mail', side_effect=OSError), self.assertLogs(
            'orders.notifications', 'ERROR'
        ):
            self.make_ready(order)
        order.refresh_from_db()
        self.assertEqual(order.status, READY)

    @override_settings(MAILERS={})
    def test_works_without_a_mail_server(self):
        self.link()
        order = self.make_order()
        self.assertContains(self.make_ready(order), 'now has a pickup notice')
