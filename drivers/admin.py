from django.contrib import admin

from core.services import record_audit
from .models import Driver, DriverUnavailablePeriod


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone', 'vetting_status', 'employment_status', 'availability_status', 'driving_permit_expiry')
    list_filter = ('vetting_status', 'employment_status', 'availability_status')
    search_fields = ('full_name', 'phone', 'email', 'national_id_reference', 'driving_permit_number')
    readonly_fields = ('date_added', 'updated_at', 'created_by', 'updated_by')
    date_hierarchy = 'date_added'

    def save_model(self, request, obj, form, change):
        old_status = None
        if change:
            old_status = Driver.objects.filter(pk=obj.pk).values('vetting_status', 'employment_status', 'availability_status').first()
        else:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
        if change:
            record_audit(request.user, obj, 'driver.updated', {'fields_changed': form.changed_data, 'previous_status': old_status, 'current_status': {
                'vetting_status': obj.vetting_status, 'employment_status': obj.employment_status,
                'availability_status': obj.availability_status,
            }})
        else:
            record_audit(request.user, obj, 'driver.created', {'full_name': obj.full_name})

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DriverUnavailablePeriod)
class DriverUnavailablePeriodAdmin(admin.ModelAdmin):
    list_display = ('driver', 'start_at', 'end_at', 'reason', 'created_by')
    list_filter = ('start_at', 'end_at')
    search_fields = ('driver__full_name', 'reason')
    readonly_fields = ('created_by', 'created_at')

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        record_audit(request.user, obj, 'driver.unavailability_added' if not change else 'driver.unavailability_updated', {
            'driver': obj.driver.full_name, 'start_at': obj.start_at.isoformat(), 'end_at': obj.end_at.isoformat(),
        })

    def delete_model(self, request, obj):
        record_audit(request.user, obj, 'driver.unavailability_removed', {
            'driver': obj.driver.full_name, 'start_at': obj.start_at.isoformat(), 'end_at': obj.end_at.isoformat(),
        })
        super().delete_model(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False
