from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import User
from core.services import record_audit
from .forms import AssignmentForm, BookingForm, BookingStatusForm
from .models import Booking, BookingStatusHistory, DriverAssignment
from .services import assign_driver, change_booking_status, send_booking_received_email


staff_required = user_passes_test(lambda user: user.is_authenticated and user.is_staff, login_url='accounts:login')


def client_user(user):
    return user.is_authenticated and user.role in (User.Role.INDIVIDUAL, User.Role.BUSINESS)


@login_required
def booking_create(request):
    if not client_user(request.user):
        messages.error(request, 'A client account is required to request a driver.')
        return redirect('core:home')
    form = BookingForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            booking = form.save(commit=False)
            booking.client = request.user
            booking.save()
            BookingStatusHistory.objects.create(
                booking=booking, from_status='', to_status=Booking.Status.PENDING,
                actor=request.user, note='Booking request submitted by client.',
            )
            record_audit(request.user, booking, 'booking.created', {'reference': booking.reference})
        send_booking_received_email(booking)
        messages.success(request, f'Your request was received. Reference: {booking.reference}.')
        return redirect('bookings:detail', pk=booking.pk)
    return render(request, 'bookings/form.html', {'form': form})


@login_required
def booking_list(request):
    if not client_user(request.user):
        return redirect('core:home')
    bookings = Booking.objects.filter(client=request.user).select_related('client')
    page = Paginator(bookings, 20).get_page(request.GET.get('page'))
    return render(request, 'bookings/list.html', {'page': page})


@login_required
def booking_detail(request, pk):
    if not client_user(request.user):
        return redirect('core:home')
    booking = get_object_or_404(
        Booking.objects.prefetch_related('status_history', 'assignments__driver'),
        pk=pk, client=request.user,
    )
    if request.method == 'POST' and request.POST.get('action') == 'request_cancellation':
        if booking.status in (Booking.Status.COMPLETED, Booking.Status.CANCELLED):
            messages.error(request, 'This booking can no longer be cancelled.')
        elif booking.cancellation_requested_at:
            messages.info(request, 'A cancellation request has already been sent for this booking.')
        else:
            booking.cancellation_requested_at = timezone.now()
            booking.cancellation_reason = request.POST.get('reason', '').strip()
            booking.save(update_fields=('cancellation_requested_at', 'cancellation_reason', 'updated_at'))
            record_audit(request.user, booking, 'booking.cancellation_requested', {'reason': booking.cancellation_reason})
            messages.success(request, 'Your cancellation request was sent to NAVO.')
        return redirect('bookings:detail', pk=booking.pk)
    return render(request, 'bookings/detail.html', {'booking': booking})


@staff_required
def staff_booking_list(request):
    bookings = Booking.objects.select_related('client').all()
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    sort = request.GET.get('sort', 'newest')
    if query:
        from django.db.models import Q
        bookings = bookings.filter(Q(reference__icontains=query) | Q(client__email__icontains=query) | Q(client__first_name__icontains=query) | Q(client__last_name__icontains=query))
    if status in Booking.Status.values:
        bookings = bookings.filter(status=status)
    from django.db.models import Case, IntegerField, Value, When
    ordering = {
        'newest': '-submitted_at', 'start': 'start_date',
        'client': 'client__last_name', 'reference': 'reference',
    }
    bookings = bookings.annotate(
        _attention=Case(
            When(status__in=(Booking.Status.PENDING, Booking.Status.UNDER_REVIEW), then=Value(0)),
            default=Value(1), output_field=IntegerField(),
        ),
    ).order_by('_attention', ordering.get(sort, '-submitted_at'))
    page = Paginator(bookings, 25).get_page(request.GET.get('page'))
    return render(request, 'bookings/staff_list.html', {
        'page': page, 'query': query, 'status': status, 'statuses': Booking.Status.choices,
        'sort': sort,
    })


@staff_required
def staff_booking_detail(request, pk):
    booking = get_object_or_404(Booking.objects.select_related('client').prefetch_related('status_history', 'assignments__driver'), pk=pk)
    assignment_form = AssignmentForm(booking=booking)
    status_form = BookingStatusForm(booking=booking)
    return render(request, 'bookings/staff_detail.html', {
        'booking': booking,
        'assignment_form': assignment_form,
        'status_form': status_form,
        'driver_options': assignment_form.options,
    })


@staff_required
def staff_booking_assign(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    form = AssignmentForm(request.POST or None, booking=booking)
    if request.method == 'POST' and form.is_valid():
        try:
            assignment = assign_driver(
                booking_id=booking.pk,
                driver_id=form.cleaned_data['driver'].pk,
                actor=request.user,
                notes=form.cleaned_data['notes'],
                reassignment_reason=form.cleaned_data['reassignment_reason'],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f'{assignment.driver.full_name} was assigned to {booking.reference}.')
            return redirect('bookings:staff_detail', pk=booking.pk)
    messages.error(request, 'Please review the assignment details below.')
    return render(request, 'bookings/staff_detail.html', {
        'booking': booking,
        'assignment_form': form,
        'status_form': BookingStatusForm(booking=booking),
        'driver_options': form.options,
    })


@staff_required
def staff_booking_status(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    form = BookingStatusForm(request.POST or None, booking=booking)
    if request.method == 'POST' and form.is_valid():
        try:
            change_booking_status(
                booking_id=booking.pk,
                status=form.cleaned_data['status'],
                actor=request.user,
                note=form.cleaned_data['note'],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f'{booking.reference} status was updated.')
            return redirect('bookings:staff_detail', pk=booking.pk)
    messages.error(request, 'Please review the status change below.')
    return render(request, 'bookings/staff_detail.html', {
        'booking': booking,
        'assignment_form': AssignmentForm(booking=booking),
        'status_form': form,
        'driver_options': AssignmentForm(booking=booking).options,
    })


@staff_required
def assignment_history(request):
    assignments = DriverAssignment.objects.select_related('booking', 'driver', 'assigned_by').all()
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '')
    if query:
        from django.db.models import Q
        assignments = assignments.filter(
            Q(booking__reference__icontains=query) | Q(driver__full_name__icontains=query)
            | Q(driver__phone__icontains=query)
        )
    if status in DriverAssignment.Status.values:
        assignments = assignments.filter(status=status)
    page = Paginator(assignments, 25).get_page(request.GET.get('page'))
    return render(request, 'bookings/assignment_history.html', {
        'page': page, 'query': query, 'status': status,
        'statuses': DriverAssignment.Status.choices,
    })
