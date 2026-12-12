from django.contrib import admin
from django.utils import timezone

from .forms import BaseOrderItemFormSet, OrderItemForm
from .models import Order, OrderItem, OrderStatusHistory
from .services import log_creation


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    form = OrderItemForm
    formset = BaseOrderItemFormSet
    readonly_fields = ('unit_price', 'subtotal')

    def get_extra(self, request, obj=None, **kwargs):
        return 0 if obj else 1


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number',
        'customer',
        'status',
        'payment_status',
        'date_received',
        'due_date',
    )
    list_filter = ('status', 'payment_status', 'date_received', 'due_date')
    list_select_related = ('customer',)
    search_fields = ('order_number', 'customer__first_name', 'customer__last_name')
    autocomplete_fields = ('customer', 'created_by')
    inlines = (OrderItemInline,)
    # The system computes these from the order's items and payments.
    readonly_fields = ('order_number', 'total_weight', 'total_amount', 'payment_status')

    def get_changeform_initial_data(self, request):
        return {'created_by': request.user.pk, **super().get_changeform_initial_data(request)}

    def get_object(self, request, object_id, from_field=None):
        order = super().get_object(request, object_id, from_field)
        if order:
            order.lock_prices()
        return order

    def save_model(self, request, obj, form, change):
        """Keep the claim details and the status history in step with the status."""
        if not obj.is_claimed:
            obj.date_claimed = None
            obj.claimed_by_name = ''
        elif not obj.date_claimed:
            obj.date_claimed = timezone.now()
        super().save_model(request, obj, form, change)
        if not change:
            log_creation(obj, request.user)
        elif 'status' in form.changed_data:
            obj.status_history.create(
                old_status=form.initial['status'],
                new_status=obj.status,
                changed_by=request.user,
                remarks='Changed in the database admin',
            )


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('order', 'old_status', 'new_status', 'changed_by', 'changed_at')
    list_filter = ('new_status', 'changed_at')
    list_select_related = ('order', 'changed_by')
    search_fields = ('order__order_number',)
    autocomplete_fields = ('order', 'changed_by')
    readonly_fields = ('changed_at',)

    def get_changeform_initial_data(self, request):
        return {'changed_by': request.user.pk, **super().get_changeform_initial_data(request)}
