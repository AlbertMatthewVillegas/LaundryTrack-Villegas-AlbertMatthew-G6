from django.urls import path

from . import views

urlpatterns = [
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
    path('my-orders/<int:order_id>/', views.my_order_detail, name='my_order_detail'),
]
