from django.contrib import messages
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts.roles import staff_required
from core.pagination import paginate
from orders.models import Order

from .forms import CustomerForm
from .models import Customer


@staff_required
def customer_list(request):
    query = request.GET.get('q', '').strip()
    customers = Customer.objects.search(query).annotate(
        order_count=Count('orders'),
        unpaid_count=Count('orders', filter=~Q(orders__payment_status=Order.PaymentStatus.PAID)),
    ).order_by('last_name', 'first_name', 'pk')
    return render(
        request,
        'customers/customer_list.html',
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
        'core/form.html',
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
        'customers/customer_detail.html',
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
        'core/form.html',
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
        'core/confirm_delete.html',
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
