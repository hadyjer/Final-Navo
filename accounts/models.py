from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models


class NavoUserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', 'administrator')
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        INDIVIDUAL = 'individual', 'Individual client'
        BUSINESS = 'business', 'Business client'
        STAFF = 'staff', 'Staff'
        ADMIN = 'administrator', 'Administrator'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.INDIVIDUAL)
    email = models.EmailField(unique=True)
    objects = NavoUserManager()

    def __str__(self):
        return self.get_full_name() or self.username


class ClientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='client_profile')
    phone = models.CharField(max_length=30)
    address = models.TextField(blank=True)
    company_name = models.CharField(max_length=200, blank=True)
    business_contact_name = models.CharField(max_length=200, blank=True)
    business_registration_reference = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_business(self):
        return self.user.role == User.Role.BUSINESS

    def __str__(self):
        return self.company_name if self.is_business else str(self.user)
