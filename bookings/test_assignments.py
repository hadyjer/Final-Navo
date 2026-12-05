from datetime import timedelta, time

from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ClientProfile, User
from core.models import AuditEvent
from drivers.models import Driver
from .models import Booking, BookingStatusHistory, DriverAssignment
from .services import assign_driver, change_booking_status


class ManualAssignmentTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff@navo.test', email='staff@navo.test',
            password='SecureNavoPass!246', is_staff=True, role=User.Role.STAFF,
        )
        self.client_user = User.objects.create_user(
            username='client@navo.test', email='client@navo.test',
            password='SecureNavoPass!246', first_name='Amina',
        )
        ClientProfile.objects.create(user=self.client_user, phone='client-phone', address='Kampala')
        self.driver = self.make_driver('First Driver', 'DRIVER-PRIVATE-ID')
        self.booking = self.make_booking()
        self.client.force_login(self.staff)

    def make_driver(self, name, nid):
        return Driver.objects.create(
            full_name=name, phone='+256700111222', email='driver@example.com',
            national_id_reference=nid, driving_permit_number='DL-123',
            driving_permit_expiry=timezone.localdate() + timedelta(days=365),
            vetting_status=Driver.VettingStatus.APPROVED,
            employment_status=Driver.EmploymentStatus.ACTIVE,
        )

    def make_booking(self, **overrides):
        data = {
            'client': self.client_user, 'category': Booking.Category.PERSONAL,
            'duration_type': Booking.DurationType.HOURLY,
            'booking_type': Booking.BookingType.ONE_TIME,
            'start_date': timezone.localdate() + timedelta(days=10),
            'start_time': time(9), 'end_time': time(11),
            'pickup_location': 'Kampala', 'contact_person': 'Assignment contact',
            'contact_phone': '+256700999888', 'assignment_description': 'Office trip',
            'status': Booking.Status.CONFIRMED,
        }
        data.update(overrides)
        return Booking.objects.create(**data)

    def test_staff_can_manually_assign_and_client_gets_driver_contact_email(self):
        review = self.client.get(reverse('bookings:staff_detail', args=(self.booking.pk,)))
        self.assertEqual(review.status_code, 200)
        self.assertContains(review, self.driver.full_name)
        self.assertContains(review, 'Eligible')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse('bookings:staff_assign', args=(self.booking.pk,)), {
                'driver': str(self.driver.pk), 'notes': 'Meet at reception', 'reassignment_reason': '',
            })
        self.assertRedirects(response, reverse('bookings:staff_detail', args=(self.booking.pk,)))
        assignment = DriverAssignment.objects.get(booking=self.booking, status=DriverAssignment.Status.ACTIVE)
        self.assertEqual(assignment.driver, self.driver)
        self.assertEqual(assignment.assigned_by, self.staff)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.DRIVER_ASSIGNED)
        self.driver.refresh_from_db()
        self.assertEqual(self.driver.availability_status, Driver.AvailabilityStatus.ON_ASSIGNMENT)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.driver.full_name, mail.outbox[0].body)
        self.assertIn(self.driver.phone, mail.outbox[0].body)
        self.assertNotIn('DRIVER-PRIVATE-ID', mail.outbox[0].body)
        self.assertTrue(AuditEvent.objects.filter(action='assignment.created').exists())
        self.client.force_login(self.client_user)
        details = self.client.get(reverse('bookings:detail', args=(self.booking.pk,)))
        self.assertContains(details, self.driver.phone)
        self.assertNotContains(details, 'DRIVER-PRIVATE-ID')

    def test_assignment_is_rechecked_and_conflicts_are_rejected(self):
        assign_driver(booking_id=self.booking.pk, driver_id=self.driver.pk, actor=self.staff)
        overlapping = self.make_booking(start_time=time(10), end_time=time(12))
        with self.assertRaisesMessage(ValidationError, 'conflicting booking'):
            assign_driver(booking_id=overlapping.pk, driver_id=self.driver.pk, actor=self.staff)
        self.assertFalse(overlapping.assignments.exists())

    def test_assignment_requires_confirmed_booking_and_approved_driver(self):
        self.booking.status = Booking.Status.PENDING
        self.booking.save(update_fields=('status',))
        with self.assertRaisesMessage(ValidationError, 'confirm the booking'):
            assign_driver(booking_id=self.booking.pk, driver_id=self.driver.pk, actor=self.staff)
        self.booking.status = Booking.Status.CONFIRMED
        self.booking.save(update_fields=('status',))
        self.driver.vetting_status = Driver.VettingStatus.PENDING
        self.driver.save(update_fields=('vetting_status',))
        with self.assertRaisesMessage(ValidationError, 'Driver vetting is not approved.'):
            assign_driver(booking_id=self.booking.pk, driver_id=self.driver.pk, actor=self.staff)

    def test_reassignment_keeps_old_record_and_requires_reason(self):
        first = assign_driver(booking_id=self.booking.pk, driver_id=self.driver.pk, actor=self.staff)
        second_driver = self.make_driver('Second Driver', 'DRIVER-SECOND-ID')
        with self.assertRaisesMessage(ValidationError, 'reason for replacing'):
            assign_driver(booking_id=self.booking.pk, driver_id=second_driver.pk, actor=self.staff)
        replacement = assign_driver(
            booking_id=self.booking.pk, driver_id=second_driver.pk, actor=self.staff,
            reassignment_reason='Schedule changed',
        )
        first.refresh_from_db()
        self.assertEqual(first.status, DriverAssignment.Status.REPLACED)
        self.assertEqual(first.end_reason, 'Schedule changed')
        self.assertEqual(replacement.status, DriverAssignment.Status.ACTIVE)
        self.assertEqual(self.booking.assignments.count(), 2)

    def test_status_workflow_records_history_and_notifies_on_cancellation_and_completion(self):
        self.booking.status = Booking.Status.PENDING
        self.booking.save(update_fields=('status',))
        change_booking_status(booking_id=self.booking.pk, status=Booking.Status.UNDER_REVIEW, actor=self.staff)
        change_booking_status(booking_id=self.booking.pk, status=Booking.Status.CONFIRMED, actor=self.staff)
        assign_driver(booking_id=self.booking.pk, driver_id=self.driver.pk, actor=self.staff)
        change_booking_status(booking_id=self.booking.pk, status=Booking.Status.IN_PROGRESS, actor=self.staff)
        with self.captureOnCommitCallbacks(execute=True):
            change_booking_status(booking_id=self.booking.pk, status=Booking.Status.COMPLETED, actor=self.staff)
        self.assertEqual(self.booking.status_history.count(), 5)
        self.assertEqual(self.booking.assignments.get().status, DriverAssignment.Status.COMPLETED)
        self.driver.refresh_from_db()
        self.assertEqual(self.driver.availability_status, Driver.AvailabilityStatus.AVAILABLE)
        self.assertIn('completed', mail.outbox[-1].subject.lower())

    def test_staff_cancellation_notifies_client_with_decision_note(self):
        with self.captureOnCommitCallbacks(execute=True):
            change_booking_status(
                booking_id=self.booking.pk, status=Booking.Status.CANCELLED,
                actor=self.staff, note='Request declined by NAVO.',
            )
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.cancellation_reason, 'Request declined by NAVO.')
        self.assertIn('Request declined by NAVO.', mail.outbox[0].body)
        self.assertIn('cancelled', mail.outbox[0].subject.lower())

    def test_client_cannot_open_staff_assignment_or_booking_review(self):
        self.client.force_login(self.client_user)
        response = self.client.get(reverse('bookings:staff_detail', args=(self.booking.pk,)))
        self.assertEqual(response.status_code, 302)
        response = self.client.post(reverse('bookings:staff_assign', args=(self.booking.pk,)), {'driver': self.driver.pk})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.booking.assignments.exists())
