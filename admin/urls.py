from django.urls import path

from . import views

app_name = 'admin'

urlpatterns = [
    path('', views.index, name='index'),
    path('<slug:slug>/', views.record_list, name='record_list'),
    path('<slug:slug>/add/', views.record_add, name='record_add'),
    path('<slug:slug>/<int:pk>/', views.record_change, name='record_change'),
    path('<slug:slug>/<int:pk>/delete/', views.record_delete, name='record_delete'),
]
