from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path(
        'login/',
        views.RoleBasedLoginView.as_view(template_name='accounts/login.html'),
        name='login',
    ),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    path('register/', views.register, name='register'),
    path('profile/', views.profile, name='profile'),
    path('staff-accounts/', views.staff_account_list, name='staff_account_list'),
    path('staff-accounts/new/', views.staff_account_create, name='staff_account_create'),
    path(
        'staff-accounts/<int:user_id>/edit/',
        views.staff_account_update,
        name='staff_account_update',
    ),
    path(
        'staff-accounts/<int:user_id>/deactivate/',
        views.staff_account_deactivate,
        name='staff_account_deactivate',
    ),
    path(
        'staff-accounts/<int:user_id>/activate/',
        views.staff_account_activate,
        name='staff_account_activate',
    ),
    path(
        'staff-accounts/<int:user_id>/password/',
        views.staff_password_reset,
        name='staff_password_reset',
    ),
]
