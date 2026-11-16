from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import UserProfile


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

        self.assertEqual(response.redirect_chain, [(reverse('profile'), 302)])
        user = get_user_model().objects.get(username='freshuser')
        self.assertEqual(user.email, 'fresh@example.com')
        self.assertTrue(user.check_password('LaundryTrack!Safe2026'))
        self.assertNotEqual(user.password, 'LaundryTrack!Safe2026')
        self.assertEqual(response.context['user'].pk, user.pk)
        self.assertTrue(response.context['user'].is_authenticated)
        self.assertContains(response, 'Your profile')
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
        self.assertContains(response, 'This field is required.')
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_registration_and_login_pages_link_to_each_other(self):
        registration_response = self.client.get(reverse('register'))
        login_response = self.client.get(reverse('login'))

        self.assertContains(registration_response, f'href="{reverse("login")}"')
        self.assertContains(login_response, f'href="{reverse("register")}"')


class AuthenticationViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='authuser',
            email='auth@example.com',
            password='Auth!Safe2026',
        )

    def test_valid_credentials_log_user_in_and_redirect_to_profile(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'authuser', 'password': 'Auth!Safe2026'},
            follow=True,
        )

        self.assertEqual(response.redirect_chain, [(reverse('profile'), 302)])
        self.assertTrue(response.context['user'].is_authenticated)
        self.assertEqual(response.context['user'].pk, self.user.pk)

    def test_invalid_credentials_show_an_error(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'authuser', 'password': 'wrong-password'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct username and password.')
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
