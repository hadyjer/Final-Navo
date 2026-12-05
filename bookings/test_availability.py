from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from drivers.models import Driver, DriverUnavailablePeriod
from .availability import bookings_overlap, driver_ineligibility_reason, ensure_driver_eligible
from .models import Booking, DriverAssignment


class DriverAvailabilityTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username='staff', email='staff@navo.test', password='SecureNavoPass!246', is_staff=True)
        self.client_user = User.objects.create_user(username='client', email='client@navo.test', password='SecureNavoPass!246')
        self.driver = Driver.objects.create(
            full_name='Approved Driver', phone='123', national_id_reference='private',
            driving_permit_number='DL-1', driving_permit_expiry=timezone.localdate() + timedelta(days=200),
            years_experience=5, vetting_status=Driver.VettingStatus.APPROVED,
            employment_status=Driver.EmploymentStatus.ACTIVE,
        )
        self.start = timezone.localdate() + timedelta(days=14)

    def make_booking(self, *, client=None, **overrides):
        data = {
            'client': client or self.client_user,
            'category': Booking.Category.PERSONAL,
            'duration_type': Booking.DurationType.HOURLY,
            'booking_type': Booking.BookingType.ONE_TIME,
            'start_date': self.start,
            'start_time': time(9),
            'end_time': time(11),
            'pickup_location': 'Kampala',
            'contact_person': 'Client',
            'contact_phone': '123',
            'assignment_description': 'Trip',
        }
        data.update(overrides)
        return Booking.objects.create(**data)

    def test_only_approved_active_drivers_with_current_permits_are_eligible(self):
        booking = self.make_booking()
        self.assertIsNone(driver_ineligibility_reason(self.driver, booking))
        self.driver.vetting_status = Driver.VettingStatus.PENDING
        self.driver.save()
        self.assertIn('vetting', driver_ineligibility_reason(self.driver, booking))

    def test_inactive_or_expired_permit_prevents_assignment(self):
        booking = self.make_booking()
        self.driver.employment_status = Driver.EmploymentStatus.SUSPENDED
        self.driver.save()
        self.assertIn('actively employed', driver_ineligibility_reason(self.driver, booking))
        self.driver.employment_status = Driver.EmploymentStatus.ACTIVE
        self.driver.driving_permit_expiry = timezone.localdate() - timedelta(days=1)
        self.driver.save()
        self.assertIn('permit is expired', driver_ineligibility_reason(self.driver, booking))

    def test_manual_unavailable_period_blocks_overlapping_assignment(self):
        booking = self.make_booking()
        start_at = timezone.make_aware(datetime.combine(self.start, time(10)))
        DriverUnavailablePeriod.objects.create(
            driver=self.driver, start_at=start_at, end_at=start_at + timedelta(hours=1), reason='Leave',
        )
        self.assertIn('unavailable period', driver_ineligibility_reason(self.driver, booking))

    def test_manual_unavailable_status_is_checked_alongside_schedule_periods(self):
        booking = self.make_booking()
        self.driver.availability_status = Driver.AvailabilityStatus.UNAVAILABLE
        self.driver.save()
        self.assertIn('marked unavailable', driver_ineligibility_reason(self.driver, booking))

    def test_active_assignment_blocks_overlapping_times_but_allows_nonoverlap(self):
        current = self.make_booking()
        DriverAssignment.objects.create(booking=current, driver=self.driver, assigned_by=self.staff)
        overlap = self.make_booking(start_time=time(10), end_time=time(12))
        later = self.make_booking(start_time=time(12), end_time=time(13))
        self.assertIn('conflicting booking', driver_ineligibility_reason(self.driver, overlap))
        self.assertIsNone(driver_ineligibility_reason(self.driver, later))

    def test_weekday_recurring_schedules_conflict_only_on_shared_days_and_times(self):
        monday = self.start + timedelta(days=(0 - self.start.weekday()) % 7)
        first = self.make_booking(
            duration_type=Booking.DurationType.MONTHLY,
            booking_type=Booking.BookingType.RECURRING,
            start_date=monday, end_date=monday + timedelta(days=28),
            working_days=['mon', 'wed', 'fri'], daily_start_time=time(8), daily_end_time=time(16),
        )
        overlapping = self.make_booking(
            duration_type=Booking.DurationType.DEDICATED,
            booking_type=Booking.BookingType.RECURRING,
            start_date=monday, end_date=monday + timedelta(days=14),
            working_days=['wed'], daily_start_time=time(15), daily_end_time=time(17),
        )
        no_overlap = self.make_booking(
            duration_type=Booking.DurationType.DEDICATED,
            booking_type=Booking.BookingType.RECURRING,
            start_date=monday, end_date=monday + timedelta(days=14),
            working_days=['tue'], daily_start_time=time(9), daily_end_time=time(11),
        )
        self.assertTrue(bookings_overlap(first, overlapping))
        self.assertFalse(bookings_overlap(first, no_overlap))

    def test_ensure_driver_eligible_raises_validation_error_with_reason(self):
        booking = self.make_booking()
        self.driver.vetting_status = Driver.VettingStatus.REJECTED
        self.driver.save()
        with self.assertRaisesMessage(ValidationError, 'Driver vetting is not approved.'):
            ensure_driver_eligible(self.driver, booking)
