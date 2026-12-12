from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from accounts.roles import staff_required
from orders.models import Order
from orders.views import render_order

from .forms import PaymentForm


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
    return render_order(request, order, payment_form=form, status=400)
