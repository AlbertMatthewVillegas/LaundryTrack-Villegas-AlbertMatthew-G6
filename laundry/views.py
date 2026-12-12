from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.roles import admin_required, is_shop_admin, staff_required

from .forms import (
    ClaimForm,
    CustomerForm,
    OrderFilterForm,
    OrderForm,
    OrderItemFormSet,
    PaymentForm,
    ServiceTypeForm,
    StatusForm,
    default_due_date,
)
from .models import Customer, Order, ServiceType

PAGE_SIZE = 20


def paginate(request, queryset):
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page'))


# Customers


@staff_required
def customer_list(request):
    query = request.GET.get('q', '').strip()
    customers = Customer.objects.search(query).annotate(
        order_count=Count('orders'),
        unpaid_count=Count('orders', filter=~Q(orders__payment_status=Order.PaymentStatus.PAID)),
    ).order_by('last_name', 'first_name', 'pk')
    return render(
        request,
        'laundry/customer_list.html',
        {'page': paginate(request, customers), 'query': query},
    )


@staff_required
def customer_create(request):
    # Staff often add a customer in the middle of taking an order.
    for_order = request.GET.get('then') == 'order'
    form = CustomerForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        customer = form.save()
        messages.success(request, f'{customer} was added.')
        if for_order:
            return redirect(f'{reverse("order_create")}?customer={customer.pk}')
        return redirect('customer_detail', customer.pk)
    return render(
        request,
        'laundry/form.html',
        {
            'form': form,
            'title': 'Add customer',
            'submit_label': 'Add and start order' if for_order else 'Add customer',
            'cancel_url': reverse('order_create' if for_order else 'customer_list'),
        },
    )


@staff_required
def customer_detail(request, customer_id):
    customer = get_object_or_404(Customer, pk=customer_id)
    orders = customer.orders.with_balance()
    unpaid = list(orders.unpaid())
    return render(
        request,
        'laundry/customer_detail.html',
        {
            'customer': customer,
            'page': paginate(request, orders),
            'unpaid_orders': unpaid,
            'balance_owed': sum(order.balance for order in unpaid),
        },
    )


@staff_required
def customer_update(request, customer_id):
    customer = get_object_or_404(Customer, pk=customer_id)
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'{customer} was updated.')
        return redirect('customer_detail', customer.pk)
    return render(
        request,
        'laundry/form.html',
        {
            'form': form,
            'title': 'Edit customer',
            'submit_label': 'Save changes',
            'cancel_url': reverse('customer_detail', args=[customer.pk]),
        },
    )


@staff_required
def customer_delete(request, customer_id):
    customer = get_object_or_404(Customer, pk=customer_id)
    blocked = customer.orders.exists()
    if request.method == 'POST' and not blocked:
        name = str(customer)
        try:
            customer.delete()
        except ProtectedError:  # An order was added after the check above.
            blocked = True
        else:
            messages.success(request, f'{name} was deleted.')
            return redirect('customer_list')
    return render(
        request,
        'laundry/confirm_delete.html',
        {
            'title': f'Delete {customer}?',
            'detail': 'This removes their contact details. You cannot undo it.',
            'blocked_reason': (
                f'{customer} has orders on record, so this customer cannot be deleted.'
                if blocked
                else ''
            ),
            'submit_label': 'Delete customer',
            'cancel_url': reverse('customer_detail', args=[customer.pk]),
        },
        status=409 if blocked and request.method == 'POST' else 200,
    )


# Services


@staff_required
def service_list(request):
    services = ServiceType.objects.all()
    if not is_shop_admin(request.user):
        services = services.filter(is_active=True)
    return render(
        request,
        'laundry/service_list.html',
        {'services': services.order_by('-is_active', 'name')},
    )


def _service_form(request, service, title, submit_label):
    form = ServiceTypeForm(request.POST or None, instance=service)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()
        messages.success(request, f'{saved.name} was saved.')
        return redirect('service_list')
    return render(
        request,
        'laundry/form.html',
        {
            'form': form,
            'title': title,
            'submit_label': submit_label,
            'cancel_url': reverse('service_list'),
        },
    )


@admin_required
def service_create(request):
    return _service_form(request, None, 'Add service', 'Add service')


@admin_required
def service_update(request, service_id):
    service = get_object_or_404(ServiceType, pk=service_id)
    return _service_form(request, service, 'Edit service', 'Save changes')


def _set_service_active(request, service_id, is_active):
    service = get_object_or_404(ServiceType, pk=service_id)
    service.is_active = is_active
    service.save(update_fields=('is_active', 'updated_at'))
    messages.success(
        request, f'{service.name} was {"activated" if is_active else "deactivated"}.'
    )
    return redirect('service_list')


@admin_required
@require_POST
def service_deactivate(request, service_id):
    return _set_service_active(request, service_id, False)


@admin_required
@require_POST
def service_activate(request, service_id):
    return _set_service_active(request, service_id, True)


# Orders


@staff_required
def order_list(request):
    form = OrderFilterForm(request.GET)
    orders = form.apply(Order.objects.select_related('customer').with_balance())
    return render(
        request,
        'laundry/order_list.html',
        {'form': form, 'page': paginate(request, orders), 'filtered': bool(request.GET)},
    )


@staff_required
def order_search(request):
    """Quick search in the page header. An exact order number opens that order."""
    query = request.GET.get('q', '').strip()
    order = Order.objects.filter(order_number__iexact=query).first()
    if order:
        return redirect('order_detail', order.pk)
    return redirect(reverse('order_list', query={'q': query}))


def _render_order_form(request, form, formset, **context):
    return render(
        request,
        'laundry/order_form.html',
        {'form': form, 'formset': formset, 'prices': formset.price_list(), **context},
    )


@staff_required
def order_create(request):
    order = Order(created_by=request.user)
    if request.method == 'POST':
        form = OrderForm(request.POST, instance=order)
        formset = OrderItemFormSet(request.POST, instance=order)
        # Check both, so staff see every error at once.
        if all([form.is_valid(), formset.is_valid()]):
            with transaction.atomic():
                form.save()
                formset.save()
                order.log_creation(request.user)
            messages.success(request, f'Order {order.order_number} was created.')
            return redirect('order_detail', order.pk)
    else:
        customer_id = request.GET.get('customer', '')
        form = OrderForm(
            instance=order,
            initial={
                'customer': customer_id if customer_id.isdecimal() else None,
                'due_date': default_due_date(),
            },
        )
        formset = OrderItemFormSet(instance=order)
    return _render_order_form(
        request,
        form,
        formset,
        title='New order',
        submit_label='Create order',
        cancel_url=reverse('order_list'),
    )


@staff_required
@transaction.atomic
def order_update(request, order_id):
    # Lock the order while saving, so a payment or claim cannot land halfway through.
    orders = Order.objects.select_for_update() if request.method == 'POST' else Order.objects
    order = get_object_or_404(orders, pk=order_id)
    if order.is_claimed:
        messages.error(request, f'Order {order.order_number} is claimed and cannot be edited.')
        return redirect('order_detail', order.pk)

    order.lock_prices()
    form = OrderForm(request.POST or None, instance=order)
    formset = OrderItemFormSet(request.POST or None, instance=order)
    if request.method == 'POST' and all([form.is_valid(), formset.is_valid()]):
        form.save()
        formset.save()
        messages.success(request, f'Order {order.order_number} was updated.')
        return redirect('order_detail', order.pk)
    return _render_order_form(
        request,
        form,
        formset,
        title=f'Edit {order.order_number}',
        submit_label='Save changes',
        cancel_url=reverse('order_detail', args=[order.pk]),
    )


def _get_order(order_id):
    return get_object_or_404(Order.objects.select_related('customer', 'created_by'), pk=order_id)


def _render_order(request, order, status=200, **forms):
    balance = order.remaining_balance
    history = order.status_history.select_related('changed_by')
    reached = Order.Status.values.index(order.status)
    context = {
        'order': order,
        'items': order.items.select_related('service'),
        'payments': order.payments.select_related('received_by'),
        'history': history,
        'balance': balance,
        'steps': [
            {'label': label, 'done': index < reached, 'current': index == reached}
            for index, (_, label) in enumerate(Order.Status.choices)
        ],
        'status_form': StatusForm(order=order),
        'payment_form': PaymentForm(initial={'amount_paid': balance}),
    }
    return render(request, 'laundry/order_detail.html', context | forms, status=status)


@staff_required
def order_detail(request, order_id):
    return _render_order(request, _get_order(order_id))


@staff_required
def order_delete(request, order_id):
    order = _get_order(order_id)
    blocked = order.payments.exists()
    if request.method == 'POST' and not blocked:
        try:
            order.delete()
        except ProtectedError:  # A payment was recorded after the check above.
            blocked = True
        else:
            messages.success(request, f'Order {order.order_number} was deleted.')
            return redirect('order_list')
    return render(
        request,
        'laundry/confirm_delete.html',
        {
            'title': f'Delete order {order.order_number}?',
            'detail': (
                f'This removes the order for {order.customer}, its items, and its status '
                'history. You cannot undo it.'
            ),
            'blocked_reason': (
                f'Order {order.order_number} has payments on record, so it cannot be deleted.'
                if blocked
                else ''
            ),
            'submit_label': 'Delete order',
            'cancel_url': reverse('order_detail', args=[order.pk]),
        },
        status=409 if blocked and request.method == 'POST' else 200,
    )


@staff_required
def order_receipt(request, order_id):
    order = _get_order(order_id)
    return render(
        request,
        'laundry/receipt.html',
        {
            'order': order,
            'items': order.items.select_related('service'),
            'paid': order.amount_paid,
            'balance': order.remaining_balance,
        },
    )


@staff_required
@require_POST
def order_update_status(request, order_id):
    order = _get_order(order_id)
    form = StatusForm(request.POST, order=order)
    if form.is_valid():
        try:
            order.change_status(
                form.cleaned_data['status'], request.user, form.cleaned_data['remarks']
            )
        except ValidationError as error:
            messages.error(request, ' '.join(error.messages))
        else:
            messages.success(request, f'Status changed to {order.get_status_display()}.')
    else:
        messages.error(request, 'Choose a different status. This order may have just changed.')
    return redirect('order_detail', order.pk)


@staff_required
@transaction.atomic
def order_claim(request, order_id):
    # Lock the order, so the balance shown in the warning is the one being released.
    orders = Order.objects.select_for_update() if request.method == 'POST' else Order.objects
    order = get_object_or_404(orders, pk=order_id)
    if order.is_claimed:
        messages.error(request, f'Order {order.order_number} is already claimed.')
        return redirect('order_detail', order.pk)

    balance = order.remaining_balance
    form = ClaimForm(
        request.POST or None, balance=balance, initial={'claimed_by_name': str(order.customer)}
    )
    if request.method == 'POST' and form.is_valid():
        order.claim(request.user, form.cleaned_data['claimed_by_name'], form.cleaned_data['remarks'])
        messages.success(request, f'Order {order.order_number} was claimed.')
        return redirect('order_detail', order.pk)
    return render(
        request,
        'laundry/order_claim.html',
        {
            'order': order,
            'form': form,
            'balance': balance,
            'is_ready': order.status == Order.Status.READY_FOR_PICKUP,
        },
    )


# Payments


@staff_required
@require_POST
@transaction.atomic
def payment_create(request, order_id):
    # Lock the order, so two payments cannot both be checked against the same balance.
    order = get_object_or_404(Order.objects.select_for_update(), pk=order_id)
    form = PaymentForm(request.POST)
    form.instance.order = order
    form.instance.received_by = request.user
    if form.is_valid():
        payment = form.save()
        messages.success(
            request,
            f'Payment of ₱{payment.amount_paid:,.2f} recorded. '
            f'Remaining balance: ₱{order.remaining_balance:,.2f}.',
        )
        return redirect('order_detail', order.pk)
    return _render_order(request, order, payment_form=form, status=400)


@staff_required
def unpaid_orders(request):
    orders = (
        Order.objects.unpaid().with_balance().select_related('customer').order_by('date_received')
    )
    return render(request, 'laundry/unpaid_orders.html', {'page': paginate(request, orders)})
