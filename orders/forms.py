from datetime import datetime, time, timedelta
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from core.dates import DateRangeForm, filter_dates
from core.money import ZERO
from customers.models import Customer
from services.models import ServiceType

from .models import Order, OrderItem, compute_subtotal

MAX_ORDER_TOTAL = Decimal('9999999999.99')
DATETIME_INPUT_FORMAT = '%Y-%m-%dT%H:%M'


class CustomerChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, customer):
        return f'{customer.last_name}, {customer.first_name} · {customer.contact_number}'


def default_due_date():
    """Tomorrow at 5:00 PM, shop time."""
    tomorrow = timezone.localdate() + timedelta(days=1)
    return timezone.make_aware(datetime.combine(tomorrow, time(17, 0)))


class OrderForm(forms.ModelForm):
    customer = CustomerChoiceField(
        queryset=Customer.objects.all(),
        empty_label='Choose a customer',
    )

    class Meta:
        model = Order
        fields = ('customer', 'due_date', 'remarks')
        widgets = {
            'due_date': forms.DateTimeInput(
                attrs={'type': 'datetime-local'}, format=DATETIME_INPUT_FORMAT
            ),
            'remarks': forms.Textarea(attrs={'rows': 2}),
        }

    def clean_due_date(self):
        due_date = self.cleaned_data['due_date']
        if due_date < self.instance.date_received:
            raise ValidationError('The due date must be after the order is received.')
        return due_date


class OrderItemForm(forms.ModelForm):
    class Meta:
        model = OrderItem
        fields = ('service', 'description', 'quantity', 'weight')
        labels = {'quantity': 'Pieces', 'weight': 'Weight (kg)', 'description': 'Items'}
        widgets = {
            'description': forms.TextInput(attrs={'placeholder': 'Shirts, bedsheets'}),
            'weight': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01'}),
        }

    def __init__(self, *args, services=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['service'].empty_label = 'Choose a service'
        if services is not None:
            self.fields['service'].queryset = services

    def clean(self):
        cleaned = super().clean()
        service, weight = cleaned.get('service'), cleaned.get('weight')
        # A minimum raised later must not block edits to lines that did not change.
        if (
            service
            and weight
            and service.minimum_weight
            and weight < service.minimum_weight
            and ('service' in self.changed_data or 'weight' in self.changed_data)
        ):
            self.add_error(
                'weight',
                f'{service.name} has a minimum of {service.minimum_weight} kg. '
                f'Enter {service.minimum_weight} to charge the minimum.',
            )
        return cleaned


class BaseOrderItemFormSet(BaseInlineFormSet):
    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs['services'] = self.available_services()
        return kwargs

    def available_services(self):
        """Active services, plus retired ones this order already uses."""
        available = Q(is_active=True)
        if self.instance.pk:
            available |= Q(pk__in=self.instance.items.values('service'))
        return ServiceType.objects.filter(available)

    def price_list(self):
        """Prices and minimums for the live total on the form. The server recomputes both."""
        return {
            service.pk: {
                'price': str(self.instance.price_for(service)),
                'minimum': str(service.minimum_weight or ''),
            }
            for service in self.available_services()
        }

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        total = ZERO
        for form in self.forms:
            data = form.cleaned_data
            if not data or data.get('DELETE'):
                continue
            unchanged_service = form.instance.pk and 'service' not in form.changed_data
            price = (
                form.instance.unit_price
                if unchanged_service
                else self.instance.price_for(data['service'])
            )
            total += compute_subtotal(data['weight'], price)
        if total > MAX_ORDER_TOTAL:
            raise ValidationError('The order total is too large. Check the weights.')
        if self.instance.pk and total < self.instance.amount_paid:
            raise ValidationError(
                f'The new total (₱{total:,.2f}) is less than the '
                f'₱{self.instance.amount_paid:,.2f} already paid.'
            )


OrderItemFormSet = inlineformset_factory(
    Order,
    OrderItem,
    form=OrderItemForm,
    formset=BaseOrderItemFormSet,
    extra=0,
    min_num=1,
    max_num=30,
    validate_min=True,
    validate_max=True,
)


class StatusForm(forms.Form):
    status = forms.ChoiceField()
    remarks = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, order, **kwargs):
        super().__init__(*args, **kwargs)
        steps = [value for value in Order.Status.values if value != Order.Status.CLAIMED]
        self.fields['status'].choices = [
            (value, Order.Status(value).label) for value in steps if value != order.status
        ]
        # Suggest the next step, since that is the usual change.
        if order.status in steps[:-1]:
            self.fields['status'].initial = steps[steps.index(order.status) + 1]


class ClaimForm(forms.Form):
    claimed_by_name = forms.CharField(label='Picked up by', max_length=150)
    remarks = forms.CharField(max_length=255, required=False)
    confirm_balance = forms.BooleanField(
        label='Release the laundry with this balance unpaid',
        error_messages={'required': 'Confirm that you are releasing this order unpaid.'},
    )

    def __init__(self, *args, balance, **kwargs):
        super().__init__(*args, **kwargs)
        if balance <= 0:
            del self.fields['confirm_balance']


class OrderFilterForm(DateRangeForm):
    BALANCE_DUE = 'DUE'
    DATE_FIELDS = [
        ('date_received', 'Date received'),
        ('due_date', 'Due date'),
        ('date_claimed', 'Date claimed'),
    ]
    SORTS = [
        ('-date_received', 'Newest received'),
        ('date_received', 'Oldest received'),
        ('due_date', 'Due soonest'),
        ('-due_date', 'Due latest'),
    ]

    q = forms.CharField(
        label='Search',
        required=False,
        widget=forms.TextInput(attrs={'type': 'search', 'placeholder': 'Order number or customer'}),
    )
    status = forms.ChoiceField(required=False, choices=[('', 'Any status'), *Order.Status.choices])
    payment_status = forms.ChoiceField(
        label='Payment',
        required=False,
        choices=[
            ('', 'Any payment'),
            (BALANCE_DUE, 'Unpaid or partial'),
            *Order.PaymentStatus.choices,
        ],
    )
    date_field = forms.ChoiceField(label='Filter dates by', required=False, choices=DATE_FIELDS)
    sort = forms.ChoiceField(label='Sort by', required=False, choices=SORTS)
    overdue = forms.BooleanField(label='Overdue only', required=False)

    field_order = (
        'q', 'status', 'payment_status', 'date_field', 'date_from', 'date_to', 'sort', 'overdue',
    )

    def apply(self, orders):
        """Combine every filter that was filled in correctly."""
        self.is_valid()
        data = self.cleaned_data
        orders = orders.search(data.get('q', ''))
        if data.get('status'):
            orders = orders.filter(status=data['status'])
        if data.get('payment_status') == self.BALANCE_DUE:
            orders = orders.unpaid()
        elif data.get('payment_status'):
            orders = orders.filter(payment_status=data['payment_status'])
        if data.get('overdue'):
            orders = orders.overdue()
        date_field = data.get('date_field') or 'date_received'
        orders = filter_dates(orders, date_field, data.get('date_from'), data.get('date_to'))
        sort = data.get('sort') or '-date_received'
        return orders.order_by(sort, '-pk')
