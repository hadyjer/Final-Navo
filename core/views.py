from datetime import timedelta

from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import redirect, render


def home(request):
    return render(request, 'core/index.html')


def about(request):
    return render(request, 'core/about.html')


def services(request):
    return render(request, 'core/services.html')


def contact(request):
    if request.user.is_authenticated and getattr(request.user, 'role', '') in ('individual', 'business'):
        return redirect('bookings:create')
    return render(request, 'core/contact.html')


def thank_you(request):
    return render(request, 'core/thankyou.html')


staff_required = user_passes_test(lambda user: user.is_authenticated and user.is_staff, login_url='accounts:login')


@staff_required
def staff_dashboard(request):
    from accounts.models import User
    from bookings.models import Booking, DriverAssignment
    from drivers.models import Driver
    from drivers.services import current_availability

    clients = User.objects.filter(role__in=(User.Role.INDIVIDUAL, User.Role.BUSINESS))
    drivers = list(Driver.objects.all())
    availability_counts = {value: 0 for value, _ in Driver.AvailabilityStatus.choices}
    for driver in drivers:
        availability_counts[current_availability(driver)] += 1
    bookings = Booking.objects.all()
    context = {
        'total_clients': clients.count(),
        'individual_clients': clients.filter(role=User.Role.INDIVIDUAL).count(),
        'business_clients': clients.filter(role=User.Role.BUSINESS).count(),
        'total_drivers': len(drivers),
        'approved_drivers': Driver.objects.filter(vetting_status=Driver.VettingStatus.APPROVED).count(),
        'pending_vetting': Driver.objects.filter(vetting_status=Driver.VettingStatus.PENDING).count(),
        'available_drivers': availability_counts[Driver.AvailabilityStatus.AVAILABLE],
        'unavailable_drivers': availability_counts[Driver.AvailabilityStatus.UNAVAILABLE],
        'on_assignment_drivers': availability_counts[Driver.AvailabilityStatus.ON_ASSIGNMENT],
        'total_bookings': bookings.count(),
        'pending_bookings': bookings.filter(status=Booking.Status.PENDING).count(),
        'confirmed_bookings': bookings.filter(status=Booking.Status.CONFIRMED).count(),
        'assigned_bookings': bookings.filter(status=Booking.Status.DRIVER_ASSIGNED).count(),
        'completed_bookings': bookings.filter(status=Booking.Status.COMPLETED).count(),
        'pending_requests': bookings.filter(status__in=(Booking.Status.PENDING, Booking.Status.UNDER_REVIEW)).select_related('client')[:8],
        'recent_assignments': DriverAssignment.objects.select_related('booking', 'driver').filter(status=DriverAssignment.Status.ACTIVE)[:6],
    }
    return render(request, 'core/staff_dashboard.html', context)


@staff_required
def client_management(request):
    from accounts.models import User

    clients = User.objects.filter(role__in=(User.Role.INDIVIDUAL, User.Role.BUSINESS)).select_related('client_profile')
    query = request.GET.get('q', '').strip()
    role = request.GET.get('role', '')
    if query:
        clients = clients.filter(
            Q(email__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query)
            | Q(client_profile__company_name__icontains=query) | Q(client_profile__phone__icontains=query)
        )
    if role in (User.Role.INDIVIDUAL, User.Role.BUSINESS):
        clients = clients.filter(role=role)
    page = Paginator(clients.order_by('date_joined'), 25).get_page(request.GET.get('page'))
    return render(request, 'core/client_management.html', {
        'page': page, 'query': query, 'role': role,
        'roles': ((User.Role.INDIVIDUAL, 'Individual'), (User.Role.BUSINESS, 'Business')),
    })


@staff_required
def client_detail(request, pk):
    from accounts.models import User

    client = User.objects.filter(
        pk=pk, role__in=(User.Role.INDIVIDUAL, User.Role.BUSINESS),
    ).select_related('client_profile').first()
    if client is None:
        from django.http import Http404
        raise Http404
    bookings = client.bookings.all().prefetch_related('assignments__driver')
    return render(request, 'core/client_detail.html', {'client': client, 'bookings': bookings})


@staff_required
def reports(request):
    from bookings.models import Booking, DriverAssignment
    from django.db.models.functions import TruncMonth
    from django.utils import timezone

    twelve_months_ago = timezone.now() - timedelta(days=365)
    monthly = Booking.objects.filter(submitted_at__gte=twelve_months_ago).annotate(
        month=TruncMonth('submitted_at'),
    ).values('month').annotate(
        total=Count('id'), completed=Count('id', filter=Q(status=Booking.Status.COMPLETED)),
    ).order_by('month')
    completed = Booking.objects.filter(status=Booking.Status.COMPLETED).select_related('client').order_by('-updated_at')[:20]
    assignments = DriverAssignment.objects.select_related('booking', 'driver', 'assigned_by').order_by('-assigned_at')[:20]
    client_activity = Booking.objects.values(
        'client_id', 'client__first_name', 'client__last_name', 'client__email', 'client__role',
    ).annotate(
        total=Count('id'), completed_count=Count('id', filter=Q(status=Booking.Status.COMPLETED)),
    ).order_by('-total')[:20]
    return render(request, 'core/reports.html', {
        'monthly': monthly, 'completed': completed, 'assignments': assignments,
        'client_activity': client_activity,
    })


@staff_required
def booking_calendar(request):
    from bookings.models import Booking, DriverAssignment
    from django.utils import timezone

    today = timezone.localdate()
    until = today + timedelta(days=30)
    bookings = Booking.objects.filter(
        Q(start_date__range=(today, until))
        | Q(start_date__lte=until, end_date__gte=today)
        | Q(start_date__lte=until, end_date__isnull=True, duration_type__in=(Booking.DurationType.MONTHLY, Booking.DurationType.DEDICATED)),
    ).exclude(status__in=(Booking.Status.CANCELLED, Booking.Status.COMPLETED)).select_related('client').prefetch_related('assignments__driver').order_by('start_date', 'start_time')
    assignments = DriverAssignment.objects.filter(status=DriverAssignment.Status.ACTIVE, booking__in=bookings).select_related('driver', 'booking')
    return render(request, 'core/booking_calendar.html', {
        'bookings': bookings, 'assignments': assignments, 'today': today, 'until': until,
    })
