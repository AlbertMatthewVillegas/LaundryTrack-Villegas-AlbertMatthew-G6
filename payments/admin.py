from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'payment_id',
        'order',
        'amount_paid',
        'payment_method',
        'received_by',
        'payment_date',
    )
    list_filter = ('payment_method', 'payment_date')
    list_select_related = ('order', 'received_by')
    search_fields = ('order__order_number', 'reference_number')
    autocomplete_fields = ('order', 'received_by')

    def get_changeform_initial_data(self, request):
        return {'received_by': request.user.pk, **super().get_changeform_initial_data(request)}

    def delete_queryset(self, request, queryset):
        # Delete one at a time, so each order's payment status is recalculated.
        for payment in queryset:
            payment.delete()
