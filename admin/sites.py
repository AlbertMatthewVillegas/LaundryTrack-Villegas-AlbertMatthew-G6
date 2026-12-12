"""The database admin at /admin/. Each app lists its own tables in its `admin.py`."""
from django.contrib import admin
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from accounts.roles import is_shop_admin


class DatabaseAdminSite(admin.AdminSite):
    site_title = 'LaundryTrack admin'
    site_header = 'LaundryTrack database'
    index_title = 'Tables'
    site_url = reverse_lazy('dashboard')

    def has_permission(self, request):
        """The role decides, as on every other page. Django's `is_staff` is not enough."""
        return is_shop_admin(request.user)

    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        """Use the shop's sign-in page, and refuse people who are signed in without access."""
        if self.has_permission(request):
            return redirect('admin:index')
        if request.user.is_authenticated:
            raise PermissionDenied
        target = request.GET.get(REDIRECT_FIELD_NAME) or reverse('admin:index')
        return redirect_to_login(target, reverse('login'))
