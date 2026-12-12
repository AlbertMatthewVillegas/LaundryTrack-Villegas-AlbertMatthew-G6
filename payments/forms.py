from django import forms

from .models import Payment


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ('amount_paid', 'payment_method', 'reference_number', 'remarks')
        labels = {
            'amount_paid': 'Amount (₱)',
            'payment_method': 'Method',
            'reference_number': 'Reference number',
        }
        widgets = {'amount_paid': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['payment_method'].choices = Payment.Method.choices
        self.fields['payment_method'].initial = Payment.Method.CASH
