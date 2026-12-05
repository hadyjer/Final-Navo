from django.urls import path

from . import views

app_name = 'core'

urlpatterns = [
    path('staff/', views.staff_dashboard, name='staff_dashboard'),
    path('staff/clients/', views.client_management, name='client_management'),
    path('staff/clients/<int:pk>/', views.client_detail, name='client_detail'),
    path('staff/reports/', views.reports, name='reports'),
    path('staff/calendar/', views.booking_calendar, name='booking_calendar'),
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('services/', views.services, name='services'),
    path('contact/', views.contact, name='contact'),
    path('thank-you/', views.thank_you, name='thank_you'),
]
