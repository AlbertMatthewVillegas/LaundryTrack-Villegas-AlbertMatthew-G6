from django import forms
from django.core.exceptions import ValidationError

from .models import ServiceType


class ServiceTypeForm(forms.ModelForm):
    class Meta:
        model = ServiceType
        fields = ('name', 'description', 'price_per_kg', 'minimum_weight')
        labels = {
            'price_per_kg': 'Price per kilogram (₱)',
            'minimum_weight': 'Minimum weight (kg)',
        }
        help_texts = {
            'price_per_kg': 'A new price applies to new orders only.',
            'minimum_weight': 'Leave empty if there is no minimum.',
        }
        widgets = {'description': forms.Textarea(attrs={'rows': 2})}

    def clean_name(self):
        name = self.cleaned_data['name']
        if ServiceType.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise ValidationError('A service with this name already exists.')
        return name
