from django.contrib import admin

from core.admin_mixins import ViewOnlyMixin

from .models import Order, OrderItem, OrderStatusHistory


class OrderItemInline(ViewOnlyMixin, admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('unit_price', 'subtotal')


@admin.register(Order)
class OrderAdmin(ViewOnlyMixin, admin.ModelAdmin):
    list_display = (
        'order_number',
        'customer',
        'status',
        'payment_status',
        'date_received',
        'due_date',
    )
    list_filter = ('status', 'payment_status', 'date_received', 'due_date')
    search_fields = ('order_number', 'customer__first_name', 'customer__last_name')
    inlines = (OrderItemInline,)
    readonly_fields = ('total_weight', 'total_amount', 'date_received', 'date_claimed')


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(ViewOnlyMixin, admin.ModelAdmin):
    list_display = ('order', 'old_status', 'new_status', 'changed_by', 'changed_at')
    list_filter = ('new_status', 'changed_at')
    readonly_fields = ('changed_at',)
