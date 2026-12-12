from django.urls import reverse

from .testing import ShopTestCase, User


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
