from django.contrib import admin

from .models import Customer, Order, OrderItem, OrderStatusHistory, Payment, ServiceType


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('customer_id', 'first_name', 'last_name', 'contact_number', 'updated_at')
    search_fields = ('first_name', 'last_name', 'contact_number')


@admin.register(ServiceType)
class ServiceTypeAdmin(admin.ModelAdmin):
    list_display = ('service_id', 'name', 'price_per_kg', 'minimum_weight', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name',)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('unit_price', 'subtotal')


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
    search_fields = ('order_number', 'customer__first_name', 'customer__last_name')
    inlines = (OrderItemInline,)
    readonly_fields = ('total_weight', 'total_amount', 'date_received', 'date_claimed')


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('order', 'old_status', 'new_status', 'changed_by', 'changed_at')
    list_filter = ('new_status', 'changed_at')
    readonly_fields = ('changed_at',)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('payment_id', 'order', 'amount_paid', 'payment_method', 'received_by', 'payment_date')
    list_filter = ('payment_method', 'payment_date')
    search_fields = ('order__order_number', 'reference_number')
