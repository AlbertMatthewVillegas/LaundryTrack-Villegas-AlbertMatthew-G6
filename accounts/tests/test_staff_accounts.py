from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

User = get_user_model()
PASSWORD = 'Counter!Safe2026'


class StaffAccountTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('owner', password=PASSWORD, role=User.Role.ADMIN)
        self.staff = User.objects.create_user('counter', password=PASSWORD, role=User.Role.STAFF)
        self.client.force_login(self.admin)

    def url(self, name, user):
        return reverse(name, args=[user.pk])

    def test_admin_creates_an_account_that_can_sign_in(self):
        response = self.client.post(reverse('staff_account_create'), {
            'username': 'newstaff', 'first_name': 'Nina', 'role': 'STAFF',
            'contact_number': '0917 555 0100', 'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('staff_account_list'))
        user = User.objects.get(username='newstaff')
        self.assertEqual((user.role, user.profile.contact_number), ('STAFF', '0917 555 0100'))
        self.client.logout()
        response = self.client.post(
            reverse('login'), {'username': 'newstaff', 'password': PASSWORD}
        )
        self.assertRedirects(response, reverse('staff_dashboard'))

    def test_role_is_required(self):
        response = self.client.post(reverse('staff_account_create'), {
            'username': 'newstaff', 'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertContains(response, 'This field is required.')
        self.assertFalse(User.objects.filter(username='newstaff').exists())

    def test_admin_updates_an_account(self):
        self.client.post(self.url('staff_account_update', self.staff), {
            'username': 'counter', 'first_name': 'Nina', 'role': 'ADMIN', 'contact_number': '',
        })
        self.staff.refresh_from_db()
        self.assertEqual((self.staff.first_name, self.staff.role), ('Nina', 'ADMIN'))

    def test_deactivating_ends_access_and_activating_restores_it(self):
        staff_client = self.client_class()
        staff_client.force_login(self.staff)
        self.client.post(self.url('staff_account_deactivate', self.staff))
        self.assertEqual(staff_client.get(reverse('order_list')).status_code, 302)
        self.assertFalse(staff_client.login(username='counter', password=PASSWORD))
        self.client.post(self.url('staff_account_activate', self.staff))
        self.assertTrue(staff_client.login(username='counter', password=PASSWORD))

    def test_admin_resets_a_password(self):
        new = 'Another!Safe2027'
        self.client.post(
            self.url('staff_password_reset', self.staff),
            {'new_password1': new, 'new_password2': new},
        )
        self.staff.refresh_from_db()
        self.assertTrue(self.staff.check_password(new))

    def test_admin_cannot_remove_their_own_access(self):
        self.client.post(self.url('staff_account_deactivate', self.admin))
        self.client.post(
            self.url('staff_account_update', self.admin), {'username': 'owner', 'role': 'STAFF'}
        )
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.role, 'ADMIN')

    def test_only_a_superuser_can_manage_a_superuser(self):
        root = User.objects.create_superuser('root', password=PASSWORD)
        for name in ('staff_account_update', 'staff_account_deactivate', 'staff_password_reset'):
            with self.subTest(page=name):
                self.assertEqual(self.client.post(self.url(name, root)).status_code, 403)

    def test_staff_cannot_manage_accounts(self):
        self.client.force_login(self.staff)
        for name in ('staff_account_update', 'staff_account_deactivate',
                     'staff_account_activate', 'staff_password_reset'):
            with self.subTest(page=name):
                self.assertEqual(self.client.post(self.url(name, self.admin)).status_code, 403)


class SessionTests(TestCase):
    def setUp(self):
        User.objects.create_user('counter', password=PASSWORD, role=User.Role.STAFF)

    def test_login_returns_to_the_requested_page_only_on_this_site(self):
        for target, expected in (
            (reverse('order_list'), reverse('order_list')),
            ('https://example.com/', reverse('staff_dashboard')),
        ):
            with self.subTest(target=target):
                response = self.client.post(
                    reverse('login'),
                    {'username': 'counter', 'password': PASSWORD, 'next': target},
                )
                self.assertRedirects(response, expected)

    def test_session_expires_after_inactivity(self):
        self.client.login(username='counter', password=PASSWORD)
        self.assertEqual(self.client.get(reverse('order_list')).status_code, 200)
        session = self.client.session
        self.assertEqual(session.get_expiry_age(), 1800)
        stored = session.model.objects.get(session_key=session.session_key)
        stored.expire_date = timezone.now() - timedelta(seconds=1)
        stored.save()
        self.assertEqual(self.client.get(reverse('order_list')).status_code, 302)
