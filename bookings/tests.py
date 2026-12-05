from datetime import timedelta

from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ClientProfile, User
from .forms import BookingForm
from .models import Booking, BookingStatusHistory


class BookingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='client@example.com', email='client@example.com',
            password='SecureNavoPass!246', first_name='Amina', last_name='Client',
        )
        ClientProfile.objects.create(user=self.user, phone='+256700000001', address='Kampala')
        self.client.force_login(self.user)
        self.url = reverse('bookings:create')

    def booking_data(self, **overrides):
        data = {
            'category': 'personal', 'duration_type': 'hourly', 'booking_type': 'one_time',
            'start_date': (timezone.localdate() + timedelta(days=2)).isoformat(),
            'start_time': '09:00', 'end_time': '11:00', 'number_of_hours': '',
            'end_date': '', 'daily_working_hours': '', 'daily_start_time': '',
            'daily_end_time': '', 'working_days': [], 'pickup_location': 'Kampala',
            'destination': 'Entebbe', 'contact_person': 'Amina Client',
            'contact_phone': '+256700000001', 'assignment_description': 'Airport trip',
            'special_instructions': '',
        }
        return {**data, **overrides}

    def test_hourly_booking_creates_reference_history_and_email(self):
        response = self.client.post(self.url, self.booking_data())
        booking = Booking.objects.get(client=self.user)
        self.assertRedirects(response, reverse('bookings:detail', args=(booking.pk,)))
        self.assertTrue(booking.reference.startswith('NAV-'))
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.status_history.get().to_status, Booking.Status.PENDING)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(booking.reference, mail.outbox[0].body)

    def test_booking_references_are_unique(self):
        one = Booking.objects.create(
            client=self.user, category='personal', duration_type='hourly',
            start_date=timezone.localdate() + timedelta(days=2), start_time='09:00',
            number_of_hours=1, pickup_location='A', contact_person='A',
            contact_phone='1', assignment_description='Trip',
        )
        two = Booking.objects.create(
            client=self.user, category='airport', duration_type='hourly',
            start_date=timezone.localdate() + timedelta(days=3), start_time='09:00',
            number_of_hours=1, pickup_location='B', contact_person='A',
            contact_phone='1', assignment_description='Trip',
        )
        self.assertNotEqual(one.reference, two.reference)

    def test_daily_booking_requires_end_date_and_working_hours(self):
        form = BookingForm(self.booking_data(
            duration_type='daily', end_time='', end_date='', daily_working_hours='',
        ), user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('end_date', form.errors)
        self.assertIn('daily_working_hours', form.errors)

    def test_daily_booking_accepts_date_range_and_hours(self):
        data = self.booking_data(
            duration_type='daily', end_time='',
            end_date=(timezone.localdate() + timedelta(days=3)).isoformat(),
            daily_working_hours='8',
        )
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Booking.objects.get(client=self.user).duration_type, Booking.DurationType.DAILY)

    def test_monthly_recurring_booking_stores_one_recurrence_schedule(self):
        data = self.booking_data(
            category='monthly', duration_type='monthly', booking_type='recurring',
            end_time='', end_date='', number_of_hours='', daily_start_time='08:00',
            daily_end_time='17:00', working_days=['mon', 'tue', 'wed', 'thu', 'fri'],
        )
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        booking = Booking.objects.get(client=self.user)
        self.assertEqual(booking.working_days, ['mon', 'tue', 'wed', 'thu', 'fri'])
        self.assertEqual(Booking.objects.filter(client=self.user).count(), 1)

    def test_recurring_schedule_rejects_missing_days_or_bad_times(self):
        form = BookingForm(self.booking_data(
            booking_type='recurring', end_time='', daily_start_time='17:00',
            daily_end_time='08:00', working_days=[],
        ), user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('working_days', form.errors)
        self.assertIn('daily_end_time', form.errors)

    def test_clients_only_see_their_own_booking_records(self):
        other = User.objects.create_user(username='other@example.com', email='other@example.com', password='SecureNavoPass!246')
        Booking.objects.create(
            client=other, category='personal', duration_type='hourly',
            start_date=timezone.localdate() + timedelta(days=2), start_time='09:00',
            number_of_hours=1, pickup_location='Private', contact_person='Other',
            contact_phone='2', assignment_description='Other booking',
        )
        private_booking = Booking.objects.create(
            client=self.user, category='personal', duration_type='hourly',
            start_date=timezone.localdate() + timedelta(days=2), start_time='09:00',
            number_of_hours=1, pickup_location='Mine', contact_person='Amina',
            contact_phone='1', assignment_description='Mine',
        )
        self.assertEqual(self.client.get(reverse('bookings:list')).context['page'].paginator.count, 1)
        self.assertEqual(self.client.get(reverse('bookings:detail', args=(private_booking.pk,))).status_code, 200)
        self.assertEqual(self.client.get(reverse('bookings:detail', args=(1,))).status_code, 404)

    def test_client_can_request_cancellation_without_editing_status(self):
        booking = Booking.objects.create(
            client=self.user, category='personal', duration_type='hourly',
            start_date=timezone.localdate() + timedelta(days=2), start_time='09:00',
            number_of_hours=1, pickup_location='Mine', contact_person='Amina',
            contact_phone='1', assignment_description='Mine',
        )
        response = self.client.post(reverse('bookings:detail', args=(booking.pk,)), {
            'action': 'request_cancellation', 'reason': 'Plans changed',
        })
        booking.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(booking.cancellation_requested_at)
        self.assertEqual(booking.cancellation_reason, 'Plans changed')
        self.assertEqual(booking.status, Booking.Status.PENDING)
