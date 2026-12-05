from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import ClientProfile, User


class RegistrationForm(forms.Form):
    account_type = forms.ChoiceField(choices=(('individual', 'Individual'), ('business', 'Business')))
    full_name = forms.CharField(max_length=150, label='Full name / contact person')
    email = forms.EmailField()
    phone = forms.CharField(max_length=30)
    address = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}))
    company_name = forms.CharField(max_length=200, required=False)
    business_registration_reference = forms.CharField(max_length=120, required=False)
    password1 = forms.CharField(label='Password', widget=forms.PasswordInput)
    password2 = forms.CharField(label='Confirm password', widget=forms.PasswordInput)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists.')
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('password1') and cleaned.get('password2'):
            if cleaned['password1'] != cleaned['password2']:
                self.add_error('password2', 'The passwords do not match.')
            else:
                candidate = User(
                    username=cleaned.get('email', ''),
                    email=cleaned.get('email', ''),
                    first_name=cleaned.get('full_name', '').split(' ', 1)[0],
                )
                try:
                    validate_password(cleaned['password1'], candidate)
                except ValidationError as error:
                    self.add_error('password1', error)
        if cleaned.get('account_type') == 'business' and not cleaned.get('company_name', '').strip():
            self.add_error('company_name', 'Enter the registered business or company name.')
        return cleaned

    def save(self):
        data = self.cleaned_data
        name_parts = data['full_name'].strip().split(maxsplit=1)
        role = User.Role.BUSINESS if data['account_type'] == 'business' else User.Role.INDIVIDUAL
        user = User.objects.create_user(
            username=data['email'],
            email=data['email'],
            password=data['password1'],
            first_name=name_parts[0],
            last_name=name_parts[1] if len(name_parts) > 1 else '',
            role=role,
        )
        ClientProfile.objects.create(
            user=user,
            phone=data['phone'],
            address=data['address'],
            company_name=data.get('company_name', '').strip(),
            business_contact_name=data['full_name'].strip() if role == User.Role.BUSINESS else '',
            business_registration_reference=data.get('business_registration_reference', '').strip(),
        )
        return user


class ProfileForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30)
    address = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}))
    company_name = forms.CharField(max_length=200, required=False)
    business_registration_reference = forms.CharField(max_length=120, required=False)

    def __init__(self, *args, user, **kwargs):
        self.user = user
        profile = user.client_profile
        initial = kwargs.pop('initial', {})
        initial.update({
            'full_name': user.get_full_name(),
            'email': user.email,
            'phone': profile.phone,
            'address': profile.address,
            'company_name': profile.company_name,
            'business_registration_reference': profile.business_registration_reference,
        })
        super().__init__(*args, initial=initial, **kwargs)
        if user.role != User.Role.BUSINESS:
            self.fields.pop('company_name')
            self.fields.pop('business_registration_reference')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.exclude(pk=self.user.pk).filter(email__iexact=email).exists():
            raise ValidationError('This email address is already in use.')
        return email

    def clean(self):
        cleaned = super().clean()
        if self.user.role == User.Role.BUSINESS and not cleaned.get('company_name', '').strip():
            self.add_error('company_name', 'Enter the registered business or company name.')
        return cleaned

    def save(self):
        name_parts = self.cleaned_data['full_name'].strip().split(maxsplit=1)
        self.user.first_name = name_parts[0]
        self.user.last_name = name_parts[1] if len(name_parts) > 1 else ''
        self.user.email = self.cleaned_data['email']
        self.user.save(update_fields=['first_name', 'last_name', 'email'])
        profile = self.user.client_profile
        profile.phone = self.cleaned_data['phone']
        profile.address = self.cleaned_data['address']
        profile.company_name = self.cleaned_data.get('company_name', '').strip()
        profile.business_contact_name = self.cleaned_data['full_name'].strip() if self.user.role == User.Role.BUSINESS else ''
        profile.business_registration_reference = self.cleaned_data.get('business_registration_reference', '').strip()
        profile.save()
        return profile


class NavoAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(label='Email address', widget=forms.EmailInput(attrs={'autocomplete': 'email'}))
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}),
    )
