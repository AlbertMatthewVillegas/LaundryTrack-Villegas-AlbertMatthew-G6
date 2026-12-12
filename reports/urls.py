from django.urls import path

from . import views

urlpatterns = [
    path('reports/daily-sales/', views.daily_sales_report, name='daily_sales_report'),
    path('reports/monthly-sales/', views.monthly_sales_report, name='monthly_sales_report'),
    path('reports/unpaid/', views.unpaid_orders_report, name='unpaid_orders_report'),
    path('reports/unclaimed/', views.unclaimed_orders_report, name='unclaimed_orders_report'),
    path('reports/workload/', views.workload_report, name='workload_report'),
]
