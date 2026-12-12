from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class LaundryTrackUserManager(UserManager):
    def create_user(self, username, email=None, password=None, **extra_fields):
        if 'role' not in extra_fields:
            if extra_fields.get('is_superuser'):
                extra_fields['role'] = self.model.Role.ADMIN
            elif extra_fields.get('is_staff'):
                extra_fields['role'] = self.model.Role.STAFF
            else:
                extra_fields['role'] = None
        return super().create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', self.model.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin / Owner'
        STAFF = 'STAFF', 'Counter Staff'

    role = models.CharField(max_length=10, choices=Role.choices, null=True, blank=True)

    objects = LaundryTrackUserManager()

    @property
    def has_full_access(self):
        return self.is_active and (self.is_superuser or self.role == self.Role.ADMIN)

    # Django admin asks these before it shows or saves a record.
    def has_perm(self, perm, obj=None):
        return self.has_full_access or super().has_perm(perm, obj)

    def has_module_perms(self, app_label):
        return self.has_full_access or super().has_module_perms(app_label)


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    contact_number = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return f'{self.user.username} profile'
