import logging

from django.conf import settings
from django.core.mail import send_mail
from django.core.exceptions import ValidationError
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from core.services import record_audit
from drivers.models import Driver
from .availability import ensure_driver_eligible
from .models import Booking, BookingStatusHistory, DriverAssignment
logger = logging.getLogger(__name__)


def send_booking_received_email(booking):
    try:
        send_mail(
            'NAVO – Booking Request Received',
            render_to_string('emails/booking_received.txt', {'booking': booking}),
            settings.DEFAULT_FROM_EMAIL,
            [booking.client.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Could not send booking confirmation for %s', booking.reference)


def _send_booking_email(booking, subject, template):
    try:
        send_mail(
            subject,
            render_to_string(template, {'booking': booking, 'assignment': booking.current_assignment}),
            settings.DEFAULT_FROM_EMAIL,
            [booking.client.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Could not send %s notification for %s', subject, booking.reference)


def send_assignment_email(booking):
    _send_booking_email(booking, 'NAVO – Your Driver Has Been Assigned', 'emails/driver_assigned.txt')


def send_cancellation_email(booking):
    _send_booking_email(booking, 'NAVO – Booking Cancelled', 'emails/booking_cancelled.txt')


def send_completion_email(booking):
    _send_booking_email(booking, 'NAVO – Booking Completed', 'emails/booking_completed.txt')


@transaction.atomic
def assign_driver(*, booking_id, driver_id, actor, notes='', reassignment_reason=''):
    # All assignment and status writes lock the booking before driver rows.
    # PostgreSQL serializes competing requests for a driver's schedule before recheck.
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    current = booking.assignments.filter(status=DriverAssignment.Status.ACTIVE).select_related('driver').first()
    driver_ids = {driver_id}
    if current:
        driver_ids.add(current.driver_id)
    locked_drivers = {
        item.pk: item
        for item in Driver.objects.select_for_update().filter(pk__in=sorted(driver_ids)).order_by('pk')
    }
    driver = locked_drivers[driver_id]
    if booking.status not in (Booking.Status.CONFIRMED, Booking.Status.DRIVER_ASSIGNED):
        raise ValidationError('Review and confirm the booking before assigning a driver.')
    if booking.status in (Booking.Status.CANCELLED, Booking.Status.COMPLETED):
        raise ValidationError('A completed or cancelled booking cannot be assigned.')

    if current and current.driver_id == driver.pk:
        current.notes = notes
        current.save(update_fields=('notes',))
        return current
    if current and not reassignment_reason.strip():
        raise ValidationError('Enter a reason for replacing the current driver.')

    ensure_driver_eligible(driver, booking)
    old_status = booking.status
    if current:
        current.status = DriverAssignment.Status.REPLACED
        current.ended_at = timezone.now()
        current.end_reason = reassignment_reason.strip()
        current.save(update_fields=('status', 'ended_at', 'end_reason'))
        record_audit(actor, current, 'assignment.replaced', {'reason': current.end_reason, 'new_driver': driver.full_name})
        _refresh_assignment_availability(locked_drivers[current.driver_id], actor)

    assignment = DriverAssignment.objects.create(
        booking=booking, driver=driver, assigned_by=actor, notes=notes,
    )
    booking.status = Booking.Status.DRIVER_ASSIGNED
    booking.updated_by = actor
    booking.save(update_fields=('status', 'updated_by', 'updated_at'))
    BookingStatusHistory.objects.create(
        booking=booking, from_status=old_status, to_status=booking.status,
        actor=actor, note='Driver assigned manually by NAVO staff.',
    )
    record_audit(actor, assignment, 'assignment.created', {
        'booking': booking.reference, 'driver': driver.full_name,
    })
    if driver.availability_status != Driver.AvailabilityStatus.UNAVAILABLE:
        driver.availability_status = Driver.AvailabilityStatus.ON_ASSIGNMENT
        driver.updated_by = actor
        driver.save(update_fields=('availability_status', 'updated_by', 'updated_at'))
        record_audit(actor, driver, 'driver.availability_changed', {'availability_status': driver.availability_status})

    transaction.on_commit(lambda: send_assignment_email(booking))
    return assignment


ALLOWED_STATUS_TRANSITIONS = {
    Booking.Status.PENDING: {Booking.Status.UNDER_REVIEW, Booking.Status.CANCELLED},
    Booking.Status.UNDER_REVIEW: {Booking.Status.CONFIRMED, Booking.Status.CANCELLED, Booking.Status.PENDING},
    Booking.Status.CONFIRMED: {Booking.Status.CANCELLED},
    Booking.Status.DRIVER_ASSIGNED: {Booking.Status.IN_PROGRESS, Booking.Status.CANCELLED},
    Booking.Status.IN_PROGRESS: {Booking.Status.COMPLETED, Booking.Status.CANCELLED},
    Booking.Status.COMPLETED: set(),
    Booking.Status.CANCELLED: set(),
}


@transaction.atomic
def change_booking_status(*, booking_id, status, actor, note=''):
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if status == booking.status:
        return booking
    if status not in ALLOWED_STATUS_TRANSITIONS.get(booking.status, set()):
        raise ValidationError(f'Cannot change a {booking.get_status_display()} booking to that status.')

    old_status = booking.status
    booking.status = status
    booking.updated_by = actor
    update_fields = ['status', 'updated_by', 'updated_at']
    if status == Booking.Status.CANCELLED:
        if note.strip():
            booking.cancellation_reason = note.strip()
            update_fields.append('cancellation_reason')
        if not booking.cancellation_requested_at:
            booking.cancellation_requested_at = timezone.now()
            update_fields.append('cancellation_requested_at')
    booking.save(update_fields=update_fields)
    BookingStatusHistory.objects.create(
        booking=booking, from_status=old_status, to_status=status, actor=actor, note=note,
    )
    record_audit(actor, booking, 'booking.status_changed', {'from': old_status, 'to': status, 'note': note})

    active = booking.assignments.filter(status=DriverAssignment.Status.ACTIVE).select_related('driver').first()
    if status in (Booking.Status.CANCELLED, Booking.Status.COMPLETED) and active:
        active.status = DriverAssignment.Status.CANCELLED if status == Booking.Status.CANCELLED else DriverAssignment.Status.COMPLETED
        active.ended_at = timezone.now()
        active.end_reason = note
        active.save(update_fields=('status', 'ended_at', 'end_reason'))
        record_audit(actor, active, f'assignment.{active.status}', {'reason': note})
        driver = Driver.objects.select_for_update().get(pk=active.driver_id)
        _refresh_assignment_availability(driver, actor)

    if status == Booking.Status.CANCELLED:
        transaction.on_commit(lambda: send_cancellation_email(booking))
    elif status == Booking.Status.COMPLETED:
        transaction.on_commit(lambda: send_completion_email(booking))
    return booking


def _refresh_assignment_availability(driver, actor):
    if driver.availability_status != Driver.AvailabilityStatus.ON_ASSIGNMENT:
        return
    still_assigned = DriverAssignment.objects.filter(
        driver=driver, status=DriverAssignment.Status.ACTIVE,
    ).exists()
    if not still_assigned:
        driver.availability_status = Driver.AvailabilityStatus.AVAILABLE
        driver.updated_by = actor
        driver.save(update_fields=('availability_status', 'updated_by', 'updated_at'))
        record_audit(actor, driver, 'driver.availability_changed', {'availability_status': driver.availability_status})
