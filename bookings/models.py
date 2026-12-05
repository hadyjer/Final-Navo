import secrets
import string

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.db import models
from django.utils import timezone


class Booking(models.Model):
    class Category(models.TextChoices):
        PERSONAL = 'personal', 'Personal Driver'
        CORPORATE = 'corporate', 'Corporate Driver'
        AIRPORT = 'airport', 'Airport Transfer'
        EVENTS = 'events', 'Events and Weddings'
        MONTHLY = 'monthly', 'Monthly/Dedicated Driver'
        SCHOOL = 'school', 'School Runs'
        ERRANDS = 'errands', 'Errand Assistance'
        OTHER = 'other', 'Other'

    class DurationType(models.TextChoices):
        HOURLY = 'hourly', 'Hourly'
        DAILY = 'daily', 'Daily'
        MONTHLY = 'monthly', 'Monthly'
        DEDICATED = 'dedicated', 'Dedicated/Long-term'
        CUSTOM = 'custom', 'Custom duration'

    class BookingType(models.TextChoices):
        ONE_TIME = 'one_time', 'One-time'
        RECURRING = 'recurring', 'Recurring'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        UNDER_REVIEW = 'under_review', 'Under Review'
        CONFIRMED = 'confirmed', 'Confirmed'
        DRIVER_ASSIGNED = 'driver_assigned', 'Driver Assigned'
        IN_PROGRESS = 'in_progress', 'In Progress'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    WEEKDAYS = (
        ('mon', 'Monday'), ('tue', 'Tuesday'), ('wed', 'Wednesday'),
        ('thu', 'Thursday'), ('fri', 'Friday'), ('sat', 'Saturday'), ('sun', 'Sunday'),
    )

    reference = models.CharField(max_length=24, unique=True, editable=False)
    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='bookings')
    category = models.CharField(max_length=20, choices=Category.choices)
    duration_type = models.CharField(max_length=20, choices=DurationType.choices)
    booking_type = models.CharField(max_length=20, choices=BookingType.choices, default=BookingType.ONE_TIME)
    start_date = models.DateField()
    start_time = models.TimeField()
    end_date = models.DateField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    number_of_hours = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[MaxValueValidator(24)])
    daily_working_hours = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, validators=[MaxValueValidator(24)])
    daily_start_time = models.TimeField(null=True, blank=True)
    daily_end_time = models.TimeField(null=True, blank=True)
    working_days = models.JSONField(default=list, blank=True)
    pickup_location = models.CharField(max_length=240)
    destination = models.CharField(max_length=240, blank=True)
    contact_person = models.CharField(max_length=180)
    contact_phone = models.CharField(max_length=30)
    assignment_description = models.TextField()
    special_instructions = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    cancellation_requested_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='bookings_updated')

    class Meta:
        ordering = ('-submitted_at',)
        indexes = [models.Index(fields=('client', 'status', 'start_date'))]

    def save(self, *args, **kwargs):
        if not self.reference:
            while True:
                token = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
                candidate = f'NAV-{timezone.localdate():%Y%m}-{token}'
                if not Booking.objects.filter(reference=candidate).exists():
                    self.reference = candidate
                    break
        return super().save(*args, **kwargs)

    def clean(self):
        errors = {}
        if self.start_date and self.start_date < timezone.localdate():
            errors['start_date'] = 'Choose today or a future date.'
        if self.end_date and self.start_date and self.end_date < self.start_date:
            errors['end_date'] = 'The end date must be on or after the start date.'
        if self.duration_type == self.DurationType.HOURLY:
            if not self.end_time and not self.number_of_hours:
                errors['end_time'] = 'Enter an end time or the number of hours.'
            if self.end_time and self.start_time and self.end_date in (None, self.start_date) and self.end_time <= self.start_time:
                errors['end_time'] = 'The end time must be after the start time.'
            if self.number_of_hours is not None and self.number_of_hours <= 0:
                errors['number_of_hours'] = 'Hours must be greater than zero.'
            if self.end_date and self.start_date and self.end_date > self.start_date and not self.end_time:
                errors['end_time'] = 'Enter an end time for a booking that ends on a later date.'
        if self.duration_type == self.DurationType.CUSTOM and not self.end_time and not self.number_of_hours:
            errors['end_time'] = 'Enter an end time or the number of hours.'
        if self.duration_type == self.DurationType.DAILY:
            if not self.end_date:
                errors['end_date'] = 'Enter the final service date.'
            if not self.daily_working_hours or self.daily_working_hours <= 0:
                errors['daily_working_hours'] = 'Enter the expected daily working hours.'
        recurring = self.booking_type == self.BookingType.RECURRING or self.duration_type in (self.DurationType.MONTHLY, self.DurationType.DEDICATED)
        if recurring:
            if not self.working_days:
                errors['working_days'] = 'Select the days the driver is needed.'
            if not self.daily_start_time or not self.daily_end_time:
                errors['daily_start_time'] = 'Enter the daily schedule start and end times.'
            if self.daily_start_time and self.daily_end_time and self.daily_end_time <= self.daily_start_time:
                errors['daily_end_time'] = 'The daily end time must be after the start time.'
        if errors:
            raise ValidationError(errors)

    @property
    def current_assignment(self):
        return self.assignments.filter(status=DriverAssignment.Status.ACTIVE).select_related('driver').first()

    def __str__(self):
        return self.reference or f'Booking {self.pk or "(new)"}'


class BookingStatusHistory(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='status_history')
    from_status = models.CharField(max_length=20, choices=Booking.Status.choices, blank=True)
    to_status = models.CharField(max_length=20, choices=Booking.Status.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('created_at',)

    def __str__(self):
        return f'{self.booking.reference}: {self.from_status} → {self.to_status}'


class DriverAssignment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        REPLACED = 'replaced', 'Replaced'
        CANCELLED = 'cancelled', 'Cancelled'
        COMPLETED = 'completed', 'Completed'

    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name='assignments')
    driver = models.ForeignKey('drivers.Driver', on_delete=models.PROTECT, related_name='assignments')
    assigned_at = models.DateTimeField(auto_now_add=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    notes = models.TextField(blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.TextField(blank=True)

    class Meta:
        ordering = ('-assigned_at',)
        constraints = [
            models.UniqueConstraint(fields=('booking',), condition=models.Q(status='active'), name='one_active_assignment_per_booking'),
        ]

    def __str__(self):
        return f'{self.booking.reference} → {self.driver.full_name} ({self.get_status_display()})'

# Create your models here.
