"""
URL configuration for laundrytrack project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path
from django.views.generic import TemplateView

from accounts.views import (
    RoleBasedLoginView,
    admin_dashboard,
    customer_dashboard,
    dashboard,
    profile,
    register,
    staff_account_activate,
    staff_account_create,
    staff_account_deactivate,
    staff_account_list,
    staff_account_update,
    staff_dashboard,
    staff_password_reset,
)

urlpatterns = [
    path(
        '',
        TemplateView.as_view(template_name='hero.html'),
        name='home',
    ),
    path('admin/', admin.site.urls),
    path('login/', RoleBasedLoginView.as_view(template_name='accounts/login.html'), name='login'),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    path('register/', register, name='register'),
    path('dashboard/', dashboard, name='dashboard'),
    path('admin-dashboard/', admin_dashboard, name='admin_dashboard'),
    path('customer-dashboard/', customer_dashboard, name='customer_dashboard'),
    path('staff-dashboard/', staff_dashboard, name='staff_dashboard'),
    path('profile/', profile, name='profile'),
    path('staff-accounts/', staff_account_list, name='staff_account_list'),
    path('staff-accounts/new/', staff_account_create, name='staff_account_create'),
    path('staff-accounts/<int:user_id>/edit/', staff_account_update, name='staff_account_update'),
    path(
        'staff-accounts/<int:user_id>/deactivate/',
        staff_account_deactivate,
        name='staff_account_deactivate',
    ),
    path(
        'staff-accounts/<int:user_id>/activate/',
        staff_account_activate,
        name='staff_account_activate',
    ),
    path(
        'staff-accounts/<int:user_id>/password/',
        staff_password_reset,
        name='staff_password_reset',
    ),
    path('', include('laundry.urls')),
]
