from django.contrib import admin

from .models import Booking, BookingStatusHistory, DriverAssignment


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('reference', 'client', 'category', 'duration_type', 'start_date', 'status', 'submitted_at')
    list_filter = ('status', 'category', 'duration_type', 'booking_type', 'submitted_at', 'start_date')
    search_fields = ('reference', 'client__email', 'client__first_name', 'client__last_name', 'contact_person', 'contact_phone')
    date_hierarchy = 'submitted_at'
    readonly_fields = tuple(field.name for field in Booking._meta.fields)
    ordering = ('status', '-submitted_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BookingStatusHistory)
class BookingStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('booking', 'from_status', 'to_status', 'actor', 'created_at')
    list_filter = ('to_status', 'created_at')
    search_fields = ('booking__reference', 'actor__email', 'note')
    readonly_fields = ('booking', 'from_status', 'to_status', 'actor', 'note', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DriverAssignment)
class DriverAssignmentAdmin(admin.ModelAdmin):
    list_display = ('booking', 'driver', 'status', 'assigned_at', 'assigned_by')
    list_filter = ('status', 'assigned_at')
    search_fields = ('booking__reference', 'driver__full_name', 'driver__phone')
    readonly_fields = tuple(field.name for field in DriverAssignment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return False
