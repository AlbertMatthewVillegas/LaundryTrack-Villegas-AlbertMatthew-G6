from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile


class RegistrationViewTests(TestCase):
    def test_registration_creates_user_with_hashed_password(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'freshuser',
                'email': 'fresh@example.com',
                'password1': 'LaundryTrack!Safe2026',
                'password2': 'LaundryTrack!Safe2026',
            },
            follow=True,
        )

        self.assertEqual(response.redirect_chain, [(reverse('customer_dashboard'), 302)])
        user = get_user_model().objects.get(username='freshuser')
        self.assertEqual(user.email, 'fresh@example.com')
        self.assertIsNone(user.role)
        self.assertTrue(user.check_password('LaundryTrack!Safe2026'))
        self.assertNotEqual(user.password, 'LaundryTrack!Safe2026')
        self.assertEqual(response.context['user'].pk, user.pk)
        self.assertTrue(response.context['user'].is_authenticated)
        self.assertContains(response, 'Customer account')
        self.assertContains(response, 'Your account has been created successfully.')

    def test_registration_rejects_duplicate_username_and_email(self):
        get_user_model().objects.create_user(
            username='existinguser',
            email='existing@example.com',
            password='Existing!Safe2026',
        )

        response = self.client.post(
            reverse('register'),
            {
                'username': 'existinguser',
                'email': 'EXISTING@example.com',
                'password1': 'Another!Safe2026',
                'password2': 'Another!Safe2026',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'A user with that username already exists.')
        self.assertContains(response, 'An account with this email address already exists.')
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_registration_rejects_invalid_email_and_mismatched_passwords(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'freshuser',
                'email': 'not-an-email',
                'password1': 'LaundryTrack!Safe2026',
                'password2': 'Different!Safe2026',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a valid email address.')
        self.assertContains(response, 'didn’t match')
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_registration_requires_all_fields(self):
        response = self.client.post(reverse('register'), {})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This field is required.', count=4)
        self.assertContains(response, 'Your account was not created.')
        self.assertContains(response, 'field-group has-error', count=4)
        self.assertContains(response, 'id="id_username_error"')
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_registration_and_login_pages_link_to_each_other(self):
        registration_response = self.client.get(reverse('register'))
        login_response = self.client.get(reverse('login'))

        self.assertContains(registration_response, f'href="{reverse("login")}"')
        self.assertContains(login_response, f'href="{reverse("register")}"')


class HomePageTests(TestCase):
    def test_site_root_renders_the_hero_page(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'hero.html')
        self.assertContains(response, 'Laundry orders,')
        self.assertContains(response, 'under control.')
        self.assertContains(response, f'href="{reverse("login")}"')
        self.assertContains(response, f'href="{reverse("register")}"')


class AuthenticationViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='authuser',
            email='auth@example.com',
            password='Auth!Safe2026',
        )

    def test_valid_customer_credentials_redirect_to_customer_dashboard(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'authuser', 'password': 'Auth!Safe2026'},
            follow=True,
        )

        self.assertEqual(response.redirect_chain, [(reverse('customer_dashboard'), 302)])
        self.assertTrue(response.context['user'].is_authenticated)
        self.assertEqual(response.context['user'].pk, self.user.pk)
        self.assertContains(response, 'You have signed in successfully.', count=1)

    def test_login_requires_username_and_password(self):
        response = self.client.post(reverse('login'), {})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This field is required.', count=2)
        self.assertContains(response, 'class="field has-error"', count=2)

    def test_inactive_user_cannot_sign_in(self):
        self.user.is_active = False
        self.user.save()

        response = self.client.post(
            reverse('login'),
            {'username': 'authuser', 'password': 'Auth!Safe2026'},
        )

        self.assertContains(response, 'class="form-error"')
        self.assertFalse(response.context['user'].is_authenticated)

    def test_valid_staff_credentials_redirect_to_staff_dashboard(self):
        staff_user = get_user_model().objects.create_user(
            username='staffuser',
            email='staff@example.com',
            password='Staff!Safe2026',
            is_staff=True,
        )

        response = self.client.post(
            reverse('login'),
            {'username': staff_user.username, 'password': 'Staff!Safe2026'},
            follow=True,
        )

        self.assertEqual(staff_user.role, get_user_model().Role.STAFF)
        self.assertEqual(response.redirect_chain, [(reverse('staff_dashboard'), 302)])
        self.assertContains(response, 'Staff workspace')

    def test_valid_admin_credentials_redirect_to_admin_dashboard(self):
        admin_user = get_user_model().objects.create_superuser(
            username='adminuser',
            email='admin@example.com',
            password='Admin!Safe2026',
        )

        response = self.client.post(
            reverse('login'),
            {'username': admin_user.username, 'password': 'Admin!Safe2026'},
            follow=True,
        )

        self.assertEqual(admin_user.role, get_user_model().Role.ADMIN)
        self.assertEqual(response.redirect_chain, [(reverse('admin_dashboard'), 302)])
        self.assertContains(response, 'Admin workspace')
        self.assertContains(response, f'href="{reverse("admin:index")}"')

    def test_dashboard_entry_redirects_to_user_role_dashboard(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('dashboard'))

        self.assertRedirects(response, reverse('customer_dashboard'))

    def test_customer_cannot_open_staff_dashboard(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('staff_dashboard'))

        self.assertRedirects(response, reverse('customer_dashboard'))

    def test_customer_cannot_open_admin_dashboard(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('admin_dashboard'))

        self.assertRedirects(response, reverse('customer_dashboard'))

    def test_staff_cannot_open_customer_dashboard(self):
        staff_user = get_user_model().objects.create_user(
            username='staffuser',
            email='staff@example.com',
            password='Staff!Safe2026',
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(reverse('customer_dashboard'))

        self.assertRedirects(response, reverse('staff_dashboard'))

    def test_staff_cannot_open_admin_dashboard(self):
        staff_user = get_user_model().objects.create_user(
            username='staffuser',
            email='staff@example.com',
            password='Staff!Safe2026',
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(reverse('admin_dashboard'))

        self.assertRedirects(response, reverse('staff_dashboard'))

    def test_admin_cannot_open_staff_or_customer_dashboard(self):
        admin_user = get_user_model().objects.create_superuser(
            username='adminuser',
            email='admin@example.com',
            password='Admin!Safe2026',
        )
        self.client.force_login(admin_user)

        for dashboard_name in ('staff_dashboard', 'customer_dashboard'):
            with self.subTest(dashboard=dashboard_name):
                response = self.client.get(reverse(dashboard_name))
                self.assertRedirects(response, reverse('admin_dashboard'))

    def test_invalid_credentials_show_an_error(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'authuser', 'password': 'wrong-password'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct username and password.')
        self.assertContains(response, 'class="form-error"')
        self.assertContains(response, 'value="authuser"')
        self.assertNotContains(response, 'You have signed in successfully.')
        self.assertFalse(response.context['user'].is_authenticated)

    def test_logout_ends_the_user_session(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse('logout'), follow=True)

        self.assertEqual(response.redirect_chain, [(reverse('login'), 302)])
        self.assertFalse(response.context['user'].is_authenticated)
        self.assertNotIn('_auth_user_id', self.client.session)


class UserProfileViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='profileuser',
            email='profile@example.com',
            first_name='Profile',
            password='Profile!Safe2026',
        )
        self.other_user = get_user_model().objects.create_user(
            username='anotheruser',
            email='another@example.com',
            password='Another!Safe2026',
        )

    def test_profile_requires_login(self):
        response = self.client.get(reverse('profile'))

        self.assertRedirects(
            response,
            f'{reverse("login")}?next={reverse("profile")}',
        )
        self.assertFalse(UserProfile.objects.exists())

    def test_user_can_only_view_their_own_profile(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'profile@example.com')
        self.assertNotContains(response, 'another@example.com')
        self.assertTrue(UserProfile.objects.filter(user=self.user).exists())
        self.assertFalse(UserProfile.objects.filter(user=self.other_user).exists())

    def test_user_can_update_their_profile(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('profile'),
            {
                'first_name': 'Updated',
                'last_name': 'Member',
                'email': 'updated@example.com',
                'contact_number': '+1 555 0100',
            },
        )

        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Updated')
        self.assertEqual(self.user.last_name, 'Member')
        self.assertEqual(self.user.email, 'updated@example.com')
        self.assertEqual(self.user.profile.contact_number, '+1 555 0100')

    def test_user_cannot_change_email_to_another_users_email(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('profile'),
            {
                'first_name': 'Profile',
                'last_name': '',
                'email': self.other_user.email,
                'contact_number': '',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with this email address already exists.')
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'profile@example.com')
