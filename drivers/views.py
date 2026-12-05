from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.services import record_audit
from .forms import DriverForm, UnavailablePeriodForm
from .models import Driver, DriverUnavailablePeriod
from .services import current_availability


staff_required = user_passes_test(lambda user: user.is_authenticated and user.is_staff, login_url='accounts:login')


@staff_required
def driver_list(request):
    drivers = Driver.objects.all()
    query = request.GET.get('q', '').strip()
    vetting = request.GET.get('vetting', '')
    employment = request.GET.get('employment', '')
    availability = request.GET.get('availability', '')
    if query:
        drivers = drivers.filter(full_name__icontains=query) | drivers.filter(phone__icontains=query) | drivers.filter(email__icontains=query)
    if vetting in Driver.VettingStatus.values:
        drivers = drivers.filter(vetting_status=vetting)
    if employment in Driver.EmploymentStatus.values:
        drivers = drivers.filter(employment_status=employment)
    if availability in Driver.AvailabilityStatus.values:
        drivers = drivers.filter(availability_status=availability)
    page = Paginator(drivers.distinct(), 25).get_page(request.GET.get('page'))
    return render(request, 'drivers/list.html', {
        'page': page, 'query': query, 'vetting': vetting,
        'employment': employment, 'availability': availability,
        'vetting_choices': Driver.VettingStatus.choices,
        'employment_choices': Driver.EmploymentStatus.choices,
        'availability_choices': Driver.AvailabilityStatus.choices,
    })


@staff_required
def driver_create(request):
    form = DriverForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            driver = form.save(commit=False)
            driver.created_by = request.user
            driver.updated_by = request.user
            driver.save()
            record_audit(request.user, driver, 'driver.created', {'full_name': driver.full_name})
        messages.success(request, f'{driver.full_name} was added to the driver register.')
        return redirect('drivers:detail', pk=driver.pk)
    return render(request, 'drivers/form.html', {'form': form, 'title': 'Add driver'})


@staff_required
def driver_detail(request, pk):
    driver = get_object_or_404(Driver, pk=pk)
    periods = driver.unavailable_periods.all()
    return render(request, 'drivers/detail.html', {'driver': driver, 'periods': periods})


@staff_required
def driver_edit(request, pk):
    driver = get_object_or_404(Driver, pk=pk)
    form = DriverForm(request.POST or None, instance=driver)
    if request.method == 'POST' and form.is_valid():
        previous = Driver.objects.get(pk=driver.pk)
        with transaction.atomic():
            driver = form.save(commit=False)
            driver.updated_by = request.user
            driver.save()
            record_audit(request.user, driver, 'driver.updated', {
                'vetting_status': [previous.vetting_status, driver.vetting_status],
                'employment_status': [previous.employment_status, driver.employment_status],
                'availability_status': [previous.availability_status, driver.availability_status],
            })
        messages.success(request, f'{driver.full_name} was updated.')
        return redirect('drivers:detail', pk=driver.pk)
    return render(request, 'drivers/form.html', {'form': form, 'driver': driver, 'title': 'Edit driver'})


@staff_required
def unavailable_period_create(request, pk):
    driver = get_object_or_404(Driver, pk=pk)
    form = UnavailablePeriodForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            period = form.save(commit=False)
            period.driver = driver
            period.created_by = request.user
            period.save()
            record_audit(request.user, period, 'driver.unavailability_added', {
                'driver': driver.full_name,
                'start_at': period.start_at.isoformat(),
                'end_at': period.end_at.isoformat(),
            })
        messages.success(request, 'Unavailable period saved.')
        return redirect('drivers:detail', pk=driver.pk)
    return render(request, 'drivers/unavailable_form.html', {'driver': driver, 'form': form})


@staff_required
def availability_dashboard(request):
    drivers = Driver.objects.prefetch_related('unavailable_periods', 'assignments__booking').all()
    rows = []
    for driver in drivers:
        current = current_availability(driver)
        upcoming = driver.assignments.filter(
            status='active', booking__end_date__gte=timezone.localdate(),
        ).select_related('booking').order_by('booking__start_date')[:5]
        ongoing_open = driver.assignments.filter(
            status='active', booking__end_date__isnull=True,
            booking__start_date__lte=timezone.localdate(),
            booking__duration_type__in=('monthly', 'dedicated'),
        ).select_related('booking').order_by('booking__start_date')[:5]
        upcoming = list(upcoming) + [assignment for assignment in ongoing_open if assignment not in upcoming]
        labels = dict(Driver.AvailabilityStatus.choices)
        rows.append({'driver': driver, 'current': current, 'current_label': labels[current], 'upcoming': upcoming})
    selected = request.GET.get('status', '')
    if selected in Driver.AvailabilityStatus.values:
        rows = [row for row in rows if row['current'] == selected]
    return render(request, 'drivers/availability.html', {
        'rows': rows, 'selected': selected, 'statuses': Driver.AvailabilityStatus.choices,
        'now': timezone.now(),
    })
