from django.test import TestCase

# Create your tests here.
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ClientProfile, User
from core.models import AuditEvent
from .models import Driver, DriverUnavailablePeriod


class DriverManagementTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff@navo.test', email='staff@navo.test',
            password='SecureNavoPass!246', is_staff=True, role=User.Role.STAFF,
        )
        self.client.force_login(self.staff)

    def driver_data(self, **overrides):
        data = {
            'full_name': 'John Driver', 'phone': '+256700111222',
            'email': 'john@example.com', 'national_id_reference': 'NID-PRIVATE',
            'driving_permit_number': 'DL-123',
            'driving_permit_expiry': (timezone.localdate() + timedelta(days=300)).isoformat(),
            'years_experience': '5', 'vetting_status': 'pending',
            'vetting_date': '', 'vetting_notes': '',
            'employment_status': 'active', 'availability_status': 'available',
        }
        return {**data, **overrides}

    def test_staff_can_add_driver_and_action_is_audited(self):
        response = self.client.post(reverse('drivers:create'), self.driver_data())
        driver = Driver.objects.get(full_name='John Driver')
        self.assertRedirects(response, reverse('drivers:detail', args=(driver.pk,)))
        self.assertEqual(driver.vetting_status, Driver.VettingStatus.PENDING)
        self.assertEqual(driver.created_by, self.staff)
        self.assertTrue(AuditEvent.objects.filter(action='driver.created', object_id=str(driver.pk)).exists())

    def test_client_cannot_open_driver_register(self):
        client_user = User.objects.create_user(
            username='client@example.com', email='client@example.com', password='SecureNavoPass!246',
        )
        ClientProfile.objects.create(user=client_user, phone='123', address='Kampala')
        self.client.force_login(client_user)
        response = self.client.get(reverse('drivers:list'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('accounts:login') + '?next=' + reverse('drivers:list'))

    def test_unavailable_period_requires_positive_duration(self):
        driver = Driver.objects.create(**{
            **self.driver_data(), 'driving_permit_expiry': timezone.localdate() + timedelta(days=300),
            'vetting_date': None,
        })
        now = timezone.now()
        period = DriverUnavailablePeriod(
            driver=driver, start_at=now + timedelta(days=2), end_at=now + timedelta(days=1),
            reason='Leave',
        )
        with self.assertRaises(ValidationError):
            period.full_clean()
