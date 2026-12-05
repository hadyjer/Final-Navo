from django import forms

from .models import Driver, DriverUnavailablePeriod


class DriverForm(forms.ModelForm):
    class Meta:
        model = Driver
        exclude = ('created_by', 'updated_by', 'date_added', 'updated_at')
        widgets = {
            'driving_permit_expiry': forms.DateInput(attrs={'type': 'date'}),
            'vetting_date': forms.DateInput(attrs={'type': 'date'}),
            'vetting_notes': forms.Textarea(attrs={'rows': 4}),
        }


class UnavailablePeriodForm(forms.ModelForm):
    class Meta:
        model = DriverUnavailablePeriod
        fields = ('start_at', 'end_at', 'reason')
        widgets = {
            'start_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'end_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        }
