from django.urls import reverse

from core.testing import ShopTestCase

from .models import Customer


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
        self.assertEqual(list(response.context['page']), [unpaid, paid])  # Newest first.
        self.assertEqual(response.context['unpaid_orders'], [unpaid])
        self.assertContains(response, '₱40.00 owed')

    def test_customer_with_orders_cannot_be_deleted(self):
        self.make_order()
        response = self.client.post(reverse('customer_delete', args=[self.customer.pk]))
        self.assertContains(response, 'cannot be deleted', status_code=409)
        self.assertTrue(Customer.objects.filter(pk=self.customer.pk).exists())
