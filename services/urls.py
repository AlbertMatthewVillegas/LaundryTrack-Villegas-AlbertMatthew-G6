from django.urls import path

from . import views

urlpatterns = [
    path('services/', views.service_list, name='service_list'),
    path('services/new/', views.service_create, name='service_create'),
    path('services/<int:service_id>/edit/', views.service_update, name='service_update'),
    path(
        'services/<int:service_id>/deactivate/',
        views.service_deactivate,
        name='service_deactivate',
    ),
    path('services/<int:service_id>/activate/', views.service_activate, name='service_activate'),
]
