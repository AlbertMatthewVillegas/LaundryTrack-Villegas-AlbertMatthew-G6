from django.urls import path

from . import reports, views

urlpatterns = [
    path('customers/', views.customer_list, name='customer_list'),
    path('customers/new/', views.customer_create, name='customer_create'),
    path('customers/<int:customer_id>/', views.customer_detail, name='customer_detail'),
    path('customers/<int:customer_id>/edit/', views.customer_update, name='customer_update'),
    path('customers/<int:customer_id>/delete/', views.customer_delete, name='customer_delete'),
    path('services/', views.service_list, name='service_list'),
    path('services/new/', views.service_create, name='service_create'),
    path('services/<int:service_id>/edit/', views.service_update, name='service_update'),
    path(
        'services/<int:service_id>/deactivate/',
        views.service_deactivate,
        name='service_deactivate',
    ),
    path('services/<int:service_id>/activate/', views.service_activate, name='service_activate'),
    path('orders/', views.order_list, name='order_list'),
    path('orders/search/', views.order_search, name='order_search'),
    path('orders/unpaid/', views.unpaid_orders, name='unpaid_orders'),
    path('orders/new/', views.order_create, name='order_create'),
    path('orders/<int:order_id>/', views.order_detail, name='order_detail'),
    path('orders/<int:order_id>/edit/', views.order_update, name='order_update'),
    path('orders/<int:order_id>/delete/', views.order_delete, name='order_delete'),
    path('orders/<int:order_id>/receipt/', views.order_receipt, name='order_receipt'),
    path('orders/<int:order_id>/status/', views.order_update_status, name='order_update_status'),
    path('orders/<int:order_id>/claim/', views.order_claim, name='order_claim'),
    path('orders/<int:order_id>/payments/new/', views.payment_create, name='payment_create'),
    path('reports/daily-sales/', reports.daily_sales_report, name='daily_sales_report'),
    path('reports/monthly-sales/', reports.monthly_sales_report, name='monthly_sales_report'),
    path('reports/unpaid/', reports.unpaid_orders_report, name='unpaid_orders_report'),
    path('reports/unclaimed/', reports.unclaimed_orders_report, name='unclaimed_orders_report'),
    path('reports/workload/', reports.workload_report, name='workload_report'),
]
