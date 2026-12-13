from django.conf import settings
from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Replace


class CustomerQuerySet(models.QuerySet):
    def search(self, text):
        """Match every word against the name, or the whole text against the contact number."""
        words = text.split()
        if not words:
            return self
        by_name = Q()
        for word in words:
            by_name &= Q(first_name__icontains=word) | Q(last_name__icontains=word)

        # Compare numbers without separators, so 09171234567 finds 0917-123-4567.
        number = F('contact_number')
        for separator in ' -()':
            number = Replace(number, Value(separator), Value(''))
            text = text.replace(separator, '')
        matches = by_name
        if text:
            matches |= Q(plain_number__icontains=text)
        return self.annotate(plain_number=number).filter(matches)


class Customer(models.Model):
    customer_id = models.AutoField(primary_key=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    contact_number = models.CharField(max_length=30)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    # The account this person tracks their orders with. Staff link it, after checking who they are.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='customer',
        limit_choices_to={'role__isnull': True, 'is_superuser': False},
        verbose_name='online account',
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CustomerQuerySet.as_manager()

    class Meta:
        ordering = ('last_name', 'first_name')

    def __str__(self):
        return f'{self.first_name} {self.last_name}'
