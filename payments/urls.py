from django.urls import path

from . import views

urlpatterns = [
    path('orders/<int:order_id>/payments/new/', views.payment_create, name='payment_create'),
]
