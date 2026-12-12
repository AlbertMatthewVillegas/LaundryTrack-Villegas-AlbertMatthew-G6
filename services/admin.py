from django.contrib import admin

from .models import ServiceType


@admin.register(ServiceType)
class ServiceTypeAdmin(admin.ModelAdmin):
    list_display = ('service_id', 'name', 'price_per_kg', 'minimum_weight', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name',)
