from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, UserProfile

ACCESS_FIELDS = ('role', 'is_active', 'is_superuser')


@admin.register(User)
class LaundryTrackUserAdmin(UserAdmin):
    """The role decides access, so Django's staff flag, groups, and permissions are left out."""

    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email')}),
        ('Access', {'fields': ACCESS_FIELDS}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (('Access', {'fields': ('role',)}),)
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'is_active')
    list_filter = ('role', 'is_active', 'is_superuser')

    def get_readonly_fields(self, request, obj=None):
        # As on the Staff accounts page, Admins cannot remove their own access.
        if obj == request.user:
            return ACCESS_FIELDS
        return () if request.user.is_superuser else ('is_superuser',)

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and self._may_manage(request, obj)

    def has_delete_permission(self, request, obj=None):
        return (
            super().has_delete_permission(request, obj)
            and self._may_manage(request, obj)
            and obj != request.user
        )

    def _may_manage(self, request, obj):
        """Only a superuser may change another superuser."""
        return obj is None or not obj.is_superuser or request.user.is_superuser


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'contact_number')
    list_select_related = ('user',)
    search_fields = ('user__username', 'contact_number')
    autocomplete_fields = ('user',)
