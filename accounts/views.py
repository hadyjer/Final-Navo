from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render

from .forms import ProfileForm, RegistrationForm
from .models import User
from .services import send_welcome_email


def client_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapped(request, *args, **kwargs):
        if request.user.role not in (User.Role.INDIVIDUAL, User.Role.BUSINESS):
            messages.error(request, 'This page is for client accounts.')
            return redirect('admin:index')
        return view_func(request, *args, **kwargs)
    return wrapped


def register(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
        send_welcome_email(user)
        messages.success(request, 'Your NAVO account is ready. You can now sign in.')
        return redirect('accounts:login')
    return render(request, 'accounts/register.html', {'form': form})


@client_required
def dashboard(request):
    from django.db.models import Count, Q
    from bookings.models import Booking

    bookings = Booking.objects.filter(client=request.user)
    counts = bookings.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status__in=(Booking.Status.PENDING, Booking.Status.UNDER_REVIEW))),
        confirmed=Count('id', filter=Q(status=Booking.Status.CONFIRMED)),
        assigned=Count('id', filter=Q(status=Booking.Status.DRIVER_ASSIGNED)),
        completed=Count('id', filter=Q(status=Booking.Status.COMPLETED)),
    )
    return render(request, 'accounts/dashboard.html', {
        'profile': request.user.client_profile,
        'booking_counts': counts,
        'recent_bookings': bookings[:8],
    })


@client_required
def profile(request):
    form = ProfileForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your profile has been updated.')
        return redirect('accounts:profile')
    return render(request, 'accounts/profile.html', {'form': form})
