from django import forms
from django.utils import timezone

from drivers.models import Driver
from .availability import driver_options_for_booking
from .models import Booking, BookingStatusHistory


class BookingForm(forms.ModelForm):
    working_days = forms.MultipleChoiceField(
        choices=Booking.WEEKDAYS,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Booking
        fields = (
            'category', 'duration_type', 'booking_type', 'start_date', 'start_time',
            'end_date', 'end_time', 'number_of_hours', 'daily_working_hours',
            'daily_start_time', 'daily_end_time', 'working_days', 'pickup_location',
            'destination', 'contact_person', 'contact_phone', 'assignment_description',
            'special_instructions',
        )
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
            'daily_start_time': forms.TimeInput(attrs={'type': 'time'}),
            'daily_end_time': forms.TimeInput(attrs={'type': 'time'}),
            'assignment_description': forms.Textarea(attrs={'rows': 4}),
            'special_instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        profile = user.client_profile
        self.fields['contact_person'].initial = profile.business_contact_name or user.get_full_name()
        self.fields['contact_phone'].initial = profile.phone
        if self.instance and self.instance.pk:
            self.fields['working_days'].initial = self.instance.working_days

    def clean(self):
        cleaned = super().clean()
        duration = cleaned.get('duration_type')
        booking_type = cleaned.get('booking_type')
        start_date, end_date = cleaned.get('start_date'), cleaned.get('end_date')
        start_time, end_time = cleaned.get('start_time'), cleaned.get('end_time')
        working_days = cleaned.get('working_days') or []

        if start_date and start_date < timezone.localdate():
            self.add_error('start_date', 'Choose today or a future date.')
        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'The end date must be on or after the start date.')
        if duration == Booking.DurationType.HOURLY:
            if not end_time and not cleaned.get('number_of_hours'):
                self.add_error('number_of_hours', 'Enter an end time or the number of hours.')
            if end_time and start_time and end_date in (None, start_date) and end_time <= start_time:
                self.add_error('end_time', 'The end time must be after the start time.')
        if duration == Booking.DurationType.DAILY:
            if not end_date:
                self.add_error('end_date', 'Enter the final service date.')
            if not cleaned.get('daily_working_hours'):
                self.add_error('daily_working_hours', 'Enter the expected daily working hours.')
        if duration in (Booking.DurationType.MONTHLY, Booking.DurationType.DEDICATED) or booking_type == Booking.BookingType.RECURRING:
            if not working_days:
                self.add_error('working_days', 'Select the days the driver is needed.')
            if not cleaned.get('daily_start_time') or not cleaned.get('daily_end_time'):
                self.add_error('daily_start_time', 'Enter the daily working hours.')
            elif cleaned['daily_end_time'] <= cleaned['daily_start_time']:
                self.add_error('daily_end_time', 'The daily end time must be after the start time.')
        return cleaned

    def save(self, commit=True):
        booking = super().save(commit=False)
        booking.working_days = self.cleaned_data.get('working_days') or []
        if commit:
            booking.save()
            self.save_m2m()
        return booking


class AssignmentForm(forms.Form):
    driver = forms.ModelChoiceField(queryset=Driver.objects.none(), empty_label='Select an eligible driver')
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}))
    reassignment_reason = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}))

    def __init__(self, *args, booking, **kwargs):
        self.booking = booking
        super().__init__(*args, **kwargs)
        options = driver_options_for_booking(booking)
        self.options = options
        eligible_ids = [option['driver'].pk for option in options if option['eligible']]
        self.fields['driver'].queryset = Driver.objects.filter(pk__in=eligible_ids).order_by('full_name')
        if booking.assignments.filter(status='active').exists():
            self.fields['reassignment_reason'].required = True


class BookingStatusForm(forms.Form):
    status = forms.ChoiceField()
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}))

    def __init__(self, *args, booking, **kwargs):
        from .services import ALLOWED_STATUS_TRANSITIONS

        super().__init__(*args, **kwargs)
        choices = ALLOWED_STATUS_TRANSITIONS.get(booking.status, set())
        self.fields['status'].choices = [(value, Booking.Status(value).label) for value in Booking.Status.values if value in choices]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('status') == Booking.Status.CANCELLED and not cleaned.get('note', '').strip():
            self.add_error('note', 'Enter the reason for cancelling or rejecting this booking.')
        return cleaned
