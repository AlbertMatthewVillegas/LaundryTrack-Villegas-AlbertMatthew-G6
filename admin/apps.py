from django.apps import AppConfig


class AdminConfig(AppConfig):
    """LaundryTrack's own database admin at /admin/. Each table is described in `tables.py`."""

    name = 'admin'
    label = 'database_admin'  # `admin` is taken by django.contrib.admin.
