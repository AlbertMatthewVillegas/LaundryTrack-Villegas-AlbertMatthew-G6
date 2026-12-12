from decimal import Decimal

from django.urls import reverse

from core.testing import ShopTestCase

from .models import ServiceType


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
