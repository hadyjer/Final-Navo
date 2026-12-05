from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import ClientProfile, User


@admin.register(User)
class NavoUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (('NAVO account', {'fields': ('role',)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('NAVO account', {'fields': ('email', 'role')}),)
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'is_staff')
    search_fields = ('username', 'email', 'first_name', 'last_name')


@admin.register(ClientProfile)
class ClientProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'company_name', 'created_at')
    search_fields = ('user__email', 'user__first_name', 'user__last_name', 'company_name', 'phone')
