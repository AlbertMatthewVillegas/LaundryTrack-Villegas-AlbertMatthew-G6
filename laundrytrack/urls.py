"""Site URLs. Each app defines its own paths in its `urls.py`."""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path('', TemplateView.as_view(template_name='hero.html'), name='home'),
    path('admin/', admin.site.urls),
    path('', include('accounts.urls')),
    path('', include('dashboard.urls')),
    path('', include('customers.urls')),
    path('', include('services.urls')),
    path('', include('orders.urls')),
    path('', include('payments.urls')),
    path('', include('reports.urls')),
]
