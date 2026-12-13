"""Forms for the database admin. They build on each app's own forms to keep the same checks."""
from django import forms
from django.contrib.auth import get_user_model
from django.db.models import BooleanField

from accounts.forms import OptionalUniqueEmailMixin
from accounts.models import UserProfile
from customers.forms import CustomerForm
from customers.models import Customer
from orders.forms import CustomerChoiceField
from orders.models import Order, OrderStatusHistory
from payments.forms import PaymentForm
from services.forms import ServiceTypeForm


class DateTimeInput(forms.DateTimeInput):
    input_type = 'datetime-local'

    def __init__(self):
        super().__init__(attrs={'step': 1}, format='%Y-%m-%dT%H:%M:%S')


class UserRecordForm(OptionalUniqueEmailMixin, forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = (
            'username', 'email', 'first_name', 'last_name', 'role', 'is_active', 'is_superuser',
        )
        labels = {'is_active': 'Active (can sign in)', 'is_superuser': 'Superuser'}

    def __init__(self, *args, editor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].choices = [('', 'No role'), *get_user_model().Role.choices]
        # As on the Staff accounts page, Admins cannot remove their own access.
        if self.instance == editor:
            del self.fields['role'], self.fields['is_active'], self.fields['is_superuser']
        elif not editor.is_superuser:
            del self.fields['is_superuser']


class UserProfileRecordForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ('user', 'contact_number')


class CustomerRecordForm(CustomerForm):
    class Meta(CustomerForm.Meta):
        fields = (*CustomerForm.Meta.fields, 'user')
        help_texts = {'user': 'Can track this customer\'s orders. Check who they are first.'}


class ServiceTypeRecordForm(ServiceTypeForm):
    class Meta(ServiceTypeForm.Meta):
        fields = (*ServiceTypeForm.Meta.fields, 'is_active')
        labels = {**ServiceTypeForm.Meta.labels, 'is_active': 'Active (offered for new orders)'}


class OrderRecordForm(forms.ModelForm):
    customer = CustomerChoiceField(
        queryset=Customer.objects.all(), empty_label='Choose a customer'
    )

    class Meta:
        model = Order
        fields = (
            'customer', 'created_by', 'date_received', 'due_date', 'status', 'date_claimed',
            'claimed_by_name', 'remarks',
        )
        labels = {'created_by': 'Received by', 'claimed_by_name': 'Picked up by'}
        help_texts = {
            'date_claimed': 'Filled in with the current time if a claimed order has none. '
                            'Cleared if the order is not claimed.',
        }
        widgets = {
            'date_received': DateTimeInput(),
            'due_date': DateTimeInput(),
            'date_claimed': DateTimeInput(),
            'remarks': forms.Textarea(attrs={'rows': 2}),
        }

    def clean(self):
        cleaned = super().clean()
        received, due = cleaned.get('date_received'), cleaned.get('due_date')
        if received and due and due < received:
            self.add_error('due_date', 'The due date must be after the order is received.')
        return cleaned


class StatusHistoryRecordForm(forms.ModelForm):
    class Meta:
        model = OrderStatusHistory
        fields = ('order', 'old_status', 'new_status', 'changed_by', 'remarks')


class PaymentRecordForm(PaymentForm):
    class Meta(PaymentForm.Meta):
        fields = ('order', *PaymentForm.Meta.fields, 'received_by', 'payment_date')
        widgets = {**PaymentForm.Meta.widgets, 'payment_date': DateTimeInput()}


class FilterForm(forms.Form):
    """Search box, plus one menu for each field in the table's `filters`."""

    NO_VALUE = 'none'

    q = forms.CharField(
        label='Search', required=False, widget=forms.TextInput(attrs={'type': 'search'})
    )

    def __init__(self, *args, table, **kwargs):
        super().__init__(*args, **kwargs)
        self.table = table
        self.fields['q'].widget.attrs['placeholder'] = table.search_hint
        for name in table.filters:
            field = table.field(name)
            if isinstance(field, BooleanField):
                choices = [('True', 'Yes'), ('False', 'No')]
            else:
                choices = list(field.choices)
                if field.null:
                    choices.append((self.NO_VALUE, 'None'))
            self.fields[name] = forms.ChoiceField(
                label=table.label(name), required=False, choices=[('', 'Any'), *choices]
            )

    def apply(self, records):
        """Combine every filter that was filled in correctly."""
        self.is_valid()
        data = self.cleaned_data
        if data.get('q'):
            records = self.table.find(records, data['q'])
        for name in self.table.filters:
            value = data.get(name)
            if value == self.NO_VALUE:
                records = records.filter(**{f'{name}__isnull': True})
            elif value:
                records = records.filter(**{name: value})
        return records
