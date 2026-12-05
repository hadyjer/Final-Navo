from django.test import TestCase
from django.urls import reverse

from accounts.models import ClientProfile, User


class PublicWebsiteTests(TestCase):
    def test_existing_public_pages_render(self):
        for name in ('home', 'about', 'services', 'contact', 'thank_you'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(f'core:{name}')).status_code, 200)

    def test_contact_page_routes_booking_requests_to_client_accounts(self):
        response = self.client.get(reverse('core:contact'))
        self.assertContains(response, 'Request a vetted NAVO driver for your own vehicle')
        self.assertContains(response, reverse('accounts:register'))
        self.assertNotContains(response, 'formspree.io')
        self.assertNotContains(response, 'Rent a Car')


class StaffWorkspaceTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username='ops@navo.test', email='ops@navo.test',
            password='SecureNavoPass!246', is_staff=True, role=User.Role.STAFF,
        )

    def test_staff_dashboard_clients_reports_calendar_and_management_pages_render(self):
        self.client.force_login(self.staff)
        paths = (
            reverse('core:staff_dashboard'), reverse('core:client_management'),
            reverse('core:reports'), reverse('core:booking_calendar'),
            reverse('core:client_detail', args=(self.create_client(),)),
            reverse('drivers:availability'), reverse('drivers:list'),
            reverse('bookings:staff_list'), reverse('bookings:assignments'),
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def create_client(self):
        client_user = User.objects.create_user(
            username='customer@navo.test', email='customer@navo.test',
            password='SecureNavoPass!246', first_name='Customer',
        )
        ClientProfile.objects.create(user=client_user, phone='123', address='Kampala')
        return client_user.pk

    def test_client_cannot_open_staff_dashboard_or_management_routes(self):
        client_user = User.objects.create_user(
            username='client@example.com', email='client@example.com',
            password='SecureNavoPass!246',
        )
        self.client.force_login(client_user)
        response = self.client.get(reverse('core:staff_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response['Location'])
