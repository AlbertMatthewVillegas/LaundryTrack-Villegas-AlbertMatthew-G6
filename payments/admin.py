from django.contrib import admin

from core.admin_mixins import ViewOnlyMixin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(ViewOnlyMixin, admin.ModelAdmin):
    list_display = (
        'payment_id',
        'order',
        'amount_paid',
        'payment_method',
        'received_by',
        'payment_date',
    )
    list_filter = ('payment_method', 'payment_date')
    search_fields = ('order__order_number', 'reference_number')

    def has_delete_permission(self, request, obj=None):
        # The only way to correct a payment that was recorded by mistake.
        return request.user.is_superuser

    def delete_queryset(self, request, queryset):
        # Delete one at a time, so each order's payment status is recalculated.
        for payment in queryset:
            payment.delete()
