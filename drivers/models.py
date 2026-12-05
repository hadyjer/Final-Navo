from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Driver(models.Model):
    class VettingStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    class EmploymentStatus(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'
        SUSPENDED = 'suspended', 'Suspended'

    class AvailabilityStatus(models.TextChoices):
        AVAILABLE = 'available', 'Available'
        UNAVAILABLE = 'unavailable', 'Unavailable'
        ON_ASSIGNMENT = 'on_assignment', 'On assignment'

    full_name = models.CharField(max_length=180)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    national_id_reference = models.CharField(max_length=100, help_text='Restricted staff information; never shown to clients.')
    driving_permit_number = models.CharField(max_length=100)
    driving_permit_expiry = models.DateField()
    years_experience = models.PositiveSmallIntegerField(default=0)
    vetting_status = models.CharField(max_length=20, choices=VettingStatus.choices, default=VettingStatus.PENDING)
    vetting_date = models.DateField(null=True, blank=True)
    vetting_notes = models.TextField(blank=True)
    employment_status = models.CharField(max_length=20, choices=EmploymentStatus.choices, default=EmploymentStatus.ACTIVE)
    availability_status = models.CharField(max_length=20, choices=AvailabilityStatus.choices, default=AvailabilityStatus.AVAILABLE)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='drivers_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='drivers_updated')
    date_added = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('full_name',)
        indexes = [models.Index(fields=('vetting_status', 'employment_status', 'availability_status'))]

    def __str__(self):
        return self.full_name

    @property
    def permit_is_valid(self):
        return self.driving_permit_expiry >= timezone.localdate()


class DriverUnavailablePeriod(models.Model):
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, related_name='unavailable_periods')
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.CharField(max_length=240)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('start_at',)
        indexes = [models.Index(fields=('driver', 'start_at', 'end_at'))]

    def clean(self):
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValidationError({'end_at': 'The end must be after the start.'})

    def __str__(self):
        return f'{self.driver} unavailable {self.start_at:%Y-%m-%d %H:%M}'

# Create your models here.
