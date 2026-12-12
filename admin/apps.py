from django.contrib.admin.apps import AdminConfig as DjangoAdminConfig


class AdminConfig(DjangoAdminConfig):
    """Django admin with LaundryTrack's access rules.

    It keeps Django's app name and label, because migrations and `admin:` URLs depend on them.
    """

    default_site = 'admin.sites.DatabaseAdminSite'
