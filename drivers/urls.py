from django.urls import path

from . import views

app_name = 'drivers'

urlpatterns = [
    path('', views.driver_list, name='list'),
    path('availability/', views.availability_dashboard, name='availability'),
    path('add/', views.driver_create, name='create'),
    path('<int:pk>/', views.driver_detail, name='detail'),
    path('<int:pk>/edit/', views.driver_edit, name='edit'),
    path('<int:pk>/unavailable/add/', views.unavailable_period_create, name='unavailable_create'),
]
