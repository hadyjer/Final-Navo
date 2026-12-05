from django.urls import path

from . import views

app_name = 'bookings'

urlpatterns = [
    path('staff/assignments/', views.assignment_history, name='assignments'),
    path('new/', views.booking_create, name='create'),
    path('', views.booking_list, name='list'),
    path('<int:pk>/', views.booking_detail, name='detail'),
    path('staff/', views.staff_booking_list, name='staff_list'),
    path('staff/<int:pk>/', views.staff_booking_detail, name='staff_detail'),
    path('staff/<int:pk>/assign/', views.staff_booking_assign, name='staff_assign'),
    path('staff/<int:pk>/status/', views.staff_booking_status, name='staff_status'),
]
