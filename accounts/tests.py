from django.test import TestCase
from django.urls import reverse

from .models import ClientProfile, User


class RegistrationTests(TestCase):
    def setUp(self):
        self.url = reverse('accounts:register')
        self.password = 'SecureNavoPass!246'

    def test_individual_registration_creates_user_and_profile(self):
        response = self.client.post(self.url, {
            'account_type': 'individual', 'full_name': 'Amina Nsubuga',
            'email': 'amina@example.com', 'phone': '+256700000001',
            'address': 'Kampala', 'password1': self.password,
            'password2': self.password,
        })
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(email='amina@example.com')
        self.assertEqual(user.role, User.Role.INDIVIDUAL)
        self.assertTrue(user.check_password(self.password))
        self.assertEqual(user.client_profile.phone, '+256700000001')

    def test_business_registration_saves_business_contact_fields(self):
        self.client.post(self.url, {
            'account_type': 'business', 'full_name': 'Moses Okello',
            'email': 'moses@company.example', 'phone': '+256700000002',
            'address': 'Kampala', 'company_name': 'Example Ltd',
            'business_registration_reference': 'REG-123',
            'password1': self.password, 'password2': self.password,
        })
        profile = ClientProfile.objects.get(user__email='moses@company.example')
        self.assertEqual(profile.user.role, User.Role.BUSINESS)
        self.assertEqual(profile.company_name, 'Example Ltd')
        self.assertEqual(profile.business_contact_name, 'Moses Okello')

    def test_staff_role_cannot_be_selected_at_registration(self):
        response = self.client.post(self.url, {
            'account_type': 'staff', 'full_name': 'Staff Person',
            'email': 'staff@example.com', 'phone': '1', 'address': 'Kampala',
            'password1': self.password, 'password2': self.password,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='staff@example.com').exists())

    def test_registration_sends_welcome_email(self):
        from django.core import mail

        self.client.post(self.url, {
            'account_type': 'individual', 'full_name': 'Amina Nsubuga',
            'email': 'amina@example.com', 'phone': '1', 'address': 'Kampala',
            'password1': self.password, 'password2': self.password,
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('amina@example.com', mail.outbox[0].to)


class AccountAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='client@example.com', email='client@example.com',
            password='SecureNavoPass!246', first_name='Amina',
        )
        ClientProfile.objects.create(user=self.user, phone='123', address='Kampala')

    def test_login_uses_email_and_opens_client_dashboard(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'client@example.com', 'password': 'SecureNavoPass!246',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('accounts:dashboard'))
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.get(reverse('accounts:dashboard')).status_code, 200)

    def test_profile_update_keeps_email_and_name_in_sync(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:profile'), {
            'full_name': 'Amina Kato', 'email': 'amina.kato@example.com',
            'phone': '456', 'address': 'Entebbe',
        })
        self.assertRedirects(response, reverse('accounts:profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'amina.kato@example.com')
        self.assertEqual(self.user.get_full_name(), 'Amina Kato')
        self.assertEqual(self.user.client_profile.phone, '456')
        self.client.logout()
        login = self.client.post(reverse('accounts:login'), {
            'username': 'amina.kato@example.com', 'password': 'SecureNavoPass!246',
        })
        self.assertEqual(login.status_code, 302)

    def test_individual_profile_form_does_not_expose_business_fields(self):
        from .forms import ProfileForm

        form = ProfileForm(user=self.user)
        self.assertNotIn('company_name', form.fields)
        self.assertNotIn('business_registration_reference', form.fields)

    def test_django_superuser_receives_administrator_role(self):
        admin = User.objects.create_superuser(
            username='root', email='root@navo.test', password='SecureNavoPass!246',
        )
        self.assertEqual(admin.role, User.Role.ADMIN)

    def test_staff_user_cannot_open_client_dashboard(self):
        staff = User.objects.create_user(
            username='staff@example.com', email='staff@example.com',
            password='SecureNavoPass!246', role=User.Role.STAFF,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)

    def test_password_reset_page_is_available(self):
        response = self.client.get(reverse('accounts:password_reset'))
        self.assertEqual(response.status_code, 200)

    def test_password_reset_submission_redirects_to_done_page(self):
        response = self.client.post(reverse('accounts:password_reset'), {
            'email': 'unknown@navo.test',
        })
        self.assertRedirects(
            response,
            reverse('accounts:password_reset_done'),
            fetch_redirect_response=False,
        )
