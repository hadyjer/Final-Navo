from django.utils import timezone

from .models import Driver, DriverUnavailablePeriod


def current_availability(driver, *, at=None):
    at = at or timezone.localtime()
    if driver.availability_status == Driver.AvailabilityStatus.UNAVAILABLE:
        return Driver.AvailabilityStatus.UNAVAILABLE
    if DriverUnavailablePeriod.objects.filter(
        driver=driver, start_at__lte=at, end_at__gt=at,
    ).exists():
        return Driver.AvailabilityStatus.UNAVAILABLE

    from bookings.availability import _window_for_day
    from bookings.models import Booking, DriverAssignment

    assignments = DriverAssignment.objects.filter(
        driver=driver, status=DriverAssignment.Status.ACTIVE,
    ).select_related('booking')
    for assignment in assignments:
        booking = assignment.booking
        if booking.status in (Booking.Status.CANCELLED, Booking.Status.COMPLETED):
            continue
        window = _window_for_day(booking, at.date())
        if window and window[0] <= at < window[1]:
            return Driver.AvailabilityStatus.ON_ASSIGNMENT
        if booking.status == Booking.Status.IN_PROGRESS:
            return Driver.AvailabilityStatus.ON_ASSIGNMENT

    if (
        driver.vetting_status == Driver.VettingStatus.APPROVED
        and driver.employment_status == Driver.EmploymentStatus.ACTIVE
        and driver.permit_is_valid
    ):
        return Driver.AvailabilityStatus.AVAILABLE
    return Driver.AvailabilityStatus.UNAVAILABLE
