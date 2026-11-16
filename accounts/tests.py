from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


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

        self.assertEqual(response.redirect_chain, [(reverse('register'), 302)])
        user = get_user_model().objects.get(username='freshuser')
        self.assertEqual(user.email, 'fresh@example.com')
        self.assertTrue(user.check_password('LaundryTrack!Safe2026'))
        self.assertNotEqual(user.password, 'LaundryTrack!Safe2026')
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
