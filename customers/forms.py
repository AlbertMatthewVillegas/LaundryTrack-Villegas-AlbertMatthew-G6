import re

from django import forms
from django.core.exceptions import ValidationError

from .models import Customer


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ('first_name', 'last_name', 'contact_number', 'address', 'notes')
        widgets = {
            'contact_number': forms.TextInput(attrs={'type': 'tel', 'placeholder': '0917 123 4567'}),
            'address': forms.Textarea(attrs={'rows': 2}),
            'notes': forms.Textarea(
                attrs={'rows': 2, 'placeholder': 'Detergent, fabric, or handling preferences'}
            ),
        }

    def clean_contact_number(self):
        number = self.cleaned_data['contact_number']
        if not re.fullmatch(r'\+?[\d\s()-]+', number) or len(re.sub(r'\D', '', number)) < 7:
            raise ValidationError('Enter a contact number with at least 7 digits.')
        return number
