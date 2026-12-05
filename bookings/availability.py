from datetime import datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

from drivers.models import Driver, DriverUnavailablePeriod
from .models import Booking, DriverAssignment

WEEKDAY_CODES = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')


def _aware(date_value, time_value):
    return timezone.make_aware(datetime.combine(date_value, time_value))


def _single_interval(booking):
    start = _aware(booking.start_date, booking.start_time)
    if booking.end_date and booking.end_time:
        end = _aware(booking.end_date, booking.end_time)
    elif booking.end_time:
        end = _aware(booking.start_date, booking.end_time)
    elif booking.number_of_hours:
        end = start + timedelta(hours=float(booking.number_of_hours))
    else:
        return start, start + timedelta(hours=1)
    if end <= start and not booking.end_date:
        end += timedelta(days=1)
    return start, end


def _booking_end_date(booking):
    if booking.end_date:
        return booking.end_date
    if booking.booking_type == Booking.BookingType.RECURRING or booking.duration_type in (Booking.DurationType.MONTHLY, Booking.DurationType.DEDICATED):
        return None
    return booking.start_date


def _is_scheduled_recurrence(booking):
    return (
        booking.booking_type == Booking.BookingType.RECURRING
        or booking.duration_type in (Booking.DurationType.MONTHLY, Booking.DurationType.DEDICATED)
    )


def _window_for_day(booking, day):
    end_date = _booking_end_date(booking)
    if day < booking.start_date or (end_date is not None and day > end_date):
        return None

    if _is_scheduled_recurrence(booking):
        if WEEKDAY_CODES[day.weekday()] not in (booking.working_days or []):
            return None
        start_time, end_time = booking.daily_start_time, booking.daily_end_time
        if not start_time or not end_time:
            return None
        return _aware(day, start_time), _aware(day, end_time)

    if booking.duration_type == Booking.DurationType.DAILY:
        start_time = booking.daily_start_time or booking.start_time
        start = _aware(day, start_time)
        if booking.daily_end_time:
            end = _aware(day, booking.daily_end_time)
        else:
            end = start + timedelta(hours=float(booking.daily_working_hours or 8))
        return start, end

    start, end = _single_interval(booking)
    day_start = _aware(day, time.min)
    day_end = day_start + timedelta(days=1)
    segment_start, segment_end = max(start, day_start), min(end, day_end)
    return (segment_start, segment_end) if segment_start < segment_end else None


def _overlap_days(start_date, end_date):
    """Weekly schedules repeat, so the first seven shared days cover every weekday."""
    last_day = end_date if end_date is not None else start_date + timedelta(days=6)
    last_day = min(last_day, start_date + timedelta(days=6))
    day = start_date
    while day <= last_day:
        yield day
        day += timedelta(days=1)


def bookings_overlap(first, second):
    first_end = _booking_end_date(first)
    second_end = _booking_end_date(second)
    start = max(first.start_date, second.start_date)
    end_candidates = [d for d in (first_end, second_end) if d is not None]
    end = min(end_candidates) if end_candidates else None
    if end is not None and end < start:
        return False
    for day in _overlap_days(start, end):
        first_window = _window_for_day(first, day)
        second_window = _window_for_day(second, day)
        if first_window and second_window and first_window[0] < second_window[1] and second_window[0] < first_window[1]:
            return True
    return False


def booking_overlaps_unavailability(booking, period):
    local_start = timezone.localtime(period.start_at)
    local_end = timezone.localtime(period.end_at)
    start_date = max(booking.start_date, local_start.date())
    booking_end = _booking_end_date(booking)
    end_candidates = [d for d in (booking_end, local_end.date()) if d is not None]
    end_date = min(end_candidates) if end_candidates else None
    if end_date is not None and end_date < start_date:
        return False
    for day in _overlap_days(start_date, end_date):
        window = _window_for_day(booking, day)
        if window and window[0] < period.end_at and period.start_at < window[1]:
            return True
    return False


def driver_ineligibility_reason(driver, booking, *, exclude_assignment=None):
    if driver.vetting_status != Driver.VettingStatus.APPROVED:
        return 'Driver vetting is not approved.'
    if driver.employment_status != Driver.EmploymentStatus.ACTIVE:
        return 'Driver is not actively employed.'
    if not driver.permit_is_valid:
        return 'Driver permit is expired.'
    if driver.availability_status == Driver.AvailabilityStatus.UNAVAILABLE:
        return 'Driver is marked unavailable.'

    periods = DriverUnavailablePeriod.objects.filter(
        driver=driver,
        end_at__gt=timezone.make_aware(datetime.combine(booking.start_date, time.min)),
    )
    if booking.end_date:
        periods = periods.filter(start_at__lt=timezone.make_aware(datetime.combine(booking.end_date + timedelta(days=1), time.min)))
    if any(booking_overlaps_unavailability(booking, period) for period in periods):
        return 'Driver has a manually recorded unavailable period during this service.'

    assignments = DriverAssignment.objects.filter(
        driver=driver, status=DriverAssignment.Status.ACTIVE,
    ).select_related('booking')
    if exclude_assignment is not None:
        assignments = assignments.exclude(pk=exclude_assignment.pk)
    for assignment in assignments:
        if assignment.booking.status in (Booking.Status.CANCELLED, Booking.Status.COMPLETED):
            continue
        if bookings_overlap(booking, assignment.booking):
            return f'Driver has a conflicting booking ({assignment.booking.reference}).'
    return None


def driver_options_for_booking(booking):
    options = []
    for driver in Driver.objects.all().order_by('full_name'):
        reason = driver_ineligibility_reason(driver, booking)
        upcoming = list(
            driver.assignments.filter(status=DriverAssignment.Status.ACTIVE)
            .select_related('booking').order_by('booking__start_date')[:5]
        )
        options.append({'driver': driver, 'eligible': reason is None, 'reason': reason, 'upcoming': upcoming})
    return options


def ensure_driver_eligible(driver, booking, *, exclude_assignment=None):
    reason = driver_ineligibility_reason(driver, booking, exclude_assignment=exclude_assignment)
    if reason:
        raise ValidationError(reason)
    return True
