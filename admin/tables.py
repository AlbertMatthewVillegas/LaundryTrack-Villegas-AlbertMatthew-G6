"""The tables shown in the database admin. To add one, write a Table and list it in TABLES."""
from django.db import models
from django.db.models import Q
from django.http import Http404
from django.urls import reverse
from django.utils.text import capfirst

from accounts.forms import StaffAccountCreateForm
from accounts.models import User, UserProfile
from customers.models import Customer
from orders.forms import OrderItemFormSet, default_due_date
from orders.models import Order, OrderStatusHistory
from orders.services import save_order_record
from payments.models import Payment
from services.models import ServiceType

from .forms import (
    CustomerRecordForm,
    OrderRecordForm,
    PaymentRecordForm,
    ServiceTypeRecordForm,
    StatusHistoryRecordForm,
    UserProfileRecordForm,
    UserRecordForm,
)


class Table:
    slug = ''
    model = None
    form = None
    title = ''
    singular = ''
    description = ''
    columns = ()  # Shown in the list. The first one links to the record.
    computed = ()  # Shown on the record's page, but never typed in.
    money = ()
    related = ()  # Foreign keys to load with the list.
    filters = ()
    search = ()
    search_hint = ''

    # Fields and values

    def field(self, name):
        return self.model._meta.get_field(name)

    def label(self, name):
        return capfirst(self.field(name).verbose_name)

    def cell(self, record, name):
        """A value and how the templates should show it."""
        field, value = self.field(name), getattr(record, name)
        if value is None or value == '':
            return {'kind': 'empty'}
        if field.choices:
            return {
                'kind': 'badge',
                'value': getattr(record, f'get_{name}_display')(),
                'style': str(value).lower(),
            }
        if isinstance(field, models.BooleanField):
            return {
                'kind': 'badge',
                'value': 'Yes' if value else 'No',
                'style': 'paid' if value else 'inactive',
            }
        if isinstance(field, models.DateTimeField):
            return {'kind': 'date', 'value': value}
        return {'kind': 'money' if name in self.money else 'text', 'value': value}

    def facts(self, record):
        return [
            {'label': self.label(name), **self.cell(record, name)} for name in self.computed
        ]

    # Reading

    def records(self):
        return self.model.objects.select_related(*self.related)

    def find(self, records, text):
        """Every word must appear in at least one of the `search` fields."""
        for word in text.split():
            matches = Q()
            for lookup in self.search:
                matches |= Q(**{f'{lookup}__icontains': word})
            records = records.filter(matches)
        return records

    # Writing

    def initial(self, user):
        """Values a new record starts with."""
        return {}

    def get_form(self, data, record, user):
        if record is None:
            return self.form(data, initial=self.initial(user))
        form = self.form(data, instance=record)
        for field in form.fields.values():
            # Compare with the saved record, so the change log names only what changed.
            field.show_hidden_initial = False
        return form

    def get_formset(self, data, record):
        return None

    def save(self, form, formset, user):
        return form.save()

    def can_change(self, user, record):
        return True

    def can_delete(self, user, record):
        return self.can_change(user, record)

    def links(self, record):
        """Extra pages for a record, as (label, URL)."""
        return []


class UserTable(Table):
    slug = 'users'
    model = User
    form = UserRecordForm
    title, singular = 'Users', 'user'
    description = 'Accounts that can sign in, and their roles'
    columns = ('username', 'first_name', 'last_name', 'email', 'role', 'is_active')
    computed = ('date_joined', 'last_login')
    filters = ('role', 'is_active', 'is_superuser')
    search = ('username', 'first_name', 'last_name', 'email')
    search_hint = 'Username, name, or email'

    def get_form(self, data, record, user):
        if record is None:
            return StaffAccountCreateForm(data)  # Also sets the password.
        return self.form(data, instance=record, editor=user)

    def can_change(self, user, record):
        """Only a superuser may change another superuser."""
        return user.is_superuser or not record.is_superuser

    def can_delete(self, user, record):
        return self.can_change(user, record) and record != user

    def links(self, record):
        return [('Reset password', reverse('staff_password_reset', args=[record.pk]))]


class UserProfileTable(Table):
    slug = 'user-profiles'
    model = UserProfile
    form = UserProfileRecordForm
    title, singular = 'User profiles', 'user profile'
    description = 'Contact numbers for accounts'
    columns = ('user', 'contact_number')
    related = ('user',)
    search = ('user__username', 'contact_number')
    search_hint = 'Username or contact number'


class CustomerTable(Table):
    slug = 'customers'
    model = Customer
    form = CustomerRecordForm
    title, singular = 'Customers', 'customer'
    description = 'People who bring in laundry'
    columns = ('last_name', 'first_name', 'contact_number', 'user', 'updated_at')
    related = ('user',)
    computed = ('customer_id', 'created_at', 'updated_at')
    search_hint = 'Name or contact number'

    def find(self, records, text):
        return records.search(text)


class ServiceTypeTable(Table):
    slug = 'services'
    model = ServiceType
    form = ServiceTypeRecordForm
    title, singular = 'Service types', 'service type'
    description = 'Services offered and their prices'
    columns = ('name', 'price_per_kg', 'minimum_weight', 'is_active')
    computed = ('service_id', 'created_at', 'updated_at')
    money = ('price_per_kg',)
    filters = ('is_active',)
    search = ('name', 'description')
    search_hint = 'Name or description'


class OrderTable(Table):
    slug = 'orders'
    model = Order
    form = OrderRecordForm
    title, singular = 'Orders', 'order'
    description = 'Orders and the items in them'
    columns = (
        'order_number', 'customer', 'status', 'payment_status', 'total_amount', 'date_received',
        'due_date',
    )
    computed = (
        'order_number', 'payment_status', 'total_weight', 'total_amount', 'created_at',
        'updated_at',
    )
    money = ('total_amount',)
    related = ('customer',)
    filters = ('status', 'payment_status')
    search_hint = 'Order number or customer'

    def find(self, records, text):
        return records.search(text)

    def initial(self, user):
        return {'created_by': user.pk, 'due_date': default_due_date()}

    def get_formset(self, data, record):
        if record.pk:
            record.lock_prices()
        return OrderItemFormSet(data, instance=record)

    def save(self, form, formset, user):
        return save_order_record(form, formset, user)


class StatusHistoryTable(Table):
    slug = 'status-history'
    model = OrderStatusHistory
    form = StatusHistoryRecordForm
    title, singular = 'Order status history', 'status history entry'
    description = 'Log of every status change'
    columns = ('order', 'old_status', 'new_status', 'changed_by', 'changed_at')
    computed = ('history_id', 'changed_at')
    related = ('order', 'changed_by')
    filters = ('new_status',)
    search = ('order__order_number', 'changed_by__username', 'remarks')
    search_hint = 'Order number, user, or remarks'

    def initial(self, user):
        return {'changed_by': user.pk}


class PaymentTable(Table):
    slug = 'payments'
    model = Payment
    form = PaymentRecordForm
    title, singular = 'Payments', 'payment'
    description = 'Payments made against orders'
    columns = ('order', 'amount_paid', 'payment_method', 'received_by', 'payment_date')
    computed = ('payment_id',)
    money = ('amount_paid',)
    related = ('order', 'received_by')
    filters = ('payment_method',)
    search = ('order__order_number', 'reference_number', 'remarks')
    search_hint = 'Order number, reference, or remarks'

    def initial(self, user):
        return {'received_by': user.pk}

    def save(self, form, formset, user):
        # Lock the order, so a payment made at the same moment cannot exceed the balance.
        Order.objects.select_for_update().get(pk=form.instance.order_id)
        return form.save()


TABLES = {
    table.slug: table
    for table in (
        OrderTable(),
        PaymentTable(),
        StatusHistoryTable(),
        CustomerTable(),
        ServiceTypeTable(),
        UserTable(),
        UserProfileTable(),
    )
}


def get_table(slug):
    if slug not in TABLES:
        raise Http404('No such table.')
    return TABLES[slug]
