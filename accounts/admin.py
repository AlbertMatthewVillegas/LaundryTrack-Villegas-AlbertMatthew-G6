from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, UserProfile


@admin.register(User)
class LaundryTrackUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (('LaundryTrack access', {'fields': ('role',)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('LaundryTrack access', {'fields': ('role',)}),)
    list_display = UserAdmin.list_display + ('role',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'contact_number')
    search_fields = ('user__username', 'contact_number')
