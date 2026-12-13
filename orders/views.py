from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.roles import staff_required
from core.pagination import paginate
from payments.forms import PaymentForm

from .forms import (
    ClaimForm,
    OrderFilterForm,
    OrderForm,
    OrderItemFormSet,
    StatusForm,
    default_due_date,
)
from .models import Order
from .services import change_status, claim_order, create_order, update_order


@staff_required
def order_list(request):
    form = OrderFilterForm(request.GET)
    orders = form.apply(Order.objects.select_related('customer').with_balance())
    return render(
        request,
        'orders/order_list.html',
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
        'orders/order_form.html',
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
            create_order(form, formset, request.user)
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
        update_order(form, formset)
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


def render_order(request, order, status=200, **forms):
    balance = order.remaining_balance
    history = order.status_history.select_related('changed_by')
    context = {
        'order': order,
        'items': order.items.select_related('service'),
        'payments': order.payments.select_related('received_by'),
        'history': history,
        'balance': balance,
        'status_form': StatusForm(order=order),
        'payment_form': PaymentForm(initial={'amount_paid': balance}),
    }
    return render(request, 'orders/order_detail.html', context | forms, status=status)


@staff_required
def order_detail(request, order_id):
    return render_order(request, _get_order(order_id))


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
        'core/confirm_delete.html',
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
        'orders/receipt.html',
        {
            'order': order,
            'items': order.items.select_related('service'),
            'paid': order.amount_paid,
            'balance': order.remaining_balance,
        },
    )


def _say_who_was_told(request, customer):
    if customer.user:
        messages.success(request, f'{customer} now has a pickup notice in their account.')
    else:
        messages.warning(
            request,
            f'{customer} has no online account. Contact them at {customer.contact_number}.',
        )


@staff_required
@require_POST
def order_update_status(request, order_id):
    order = _get_order(order_id)
    form = StatusForm(request.POST, order=order)
    if form.is_valid():
        try:
            change_status(
                order, form.cleaned_data['status'], request.user, form.cleaned_data['remarks']
            )
        except ValidationError as error:
            messages.error(request, ' '.join(error.messages))
        else:
            messages.success(request, f'Status changed to {order.get_status_display()}.')
            if order.status == Order.Status.READY_FOR_PICKUP:
                _say_who_was_told(request, order.customer)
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
        claim_order(
            order,
            request.user,
            form.cleaned_data['claimed_by_name'],
            form.cleaned_data['remarks'],
        )
        messages.success(request, f'Order {order.order_number} was claimed.')
        return redirect('order_detail', order.pk)
    return render(
        request,
        'orders/order_claim.html',
        {
            'order': order,
            'form': form,
            'balance': balance,
            'is_ready': order.status == Order.Status.READY_FOR_PICKUP,
        },
    )


@staff_required
def unpaid_orders(request):
    orders = (
        Order.objects.unpaid().with_balance().select_related('customer').order_by('date_received')
    )
    return render(request, 'orders/unpaid_orders.html', {'page': paginate(request, orders)})


@login_required
def my_order_detail(request, order_id):
    """A customer's read-only view of their own order. Anyone else's order is not found."""
    order = get_object_or_404(Order.objects.belonging_to(request.user), pk=order_id)
    return render(
        request,
        'orders/my_order_detail.html',
        {
            'order': order,
            'items': order.items.select_related('service'),
            'payments': order.payments.order_by('payment_date'),
            'history': order.status_history.all(),
            'paid': order.amount_paid,
            'balance': order.remaining_balance,
        },
    )
