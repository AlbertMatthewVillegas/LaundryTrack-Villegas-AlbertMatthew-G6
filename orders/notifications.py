"""Tells customers with an online account that their laundry is ready for pickup."""
import logging
from functools import partial

from django.core.mail import mailers, send_mail
from django.db import transaction

from accounts.roles import is_shop_staff

from .models import Order

logger = logging.getLogger(__name__)


def notify_if_ready(order):
    """Email the customer once the change is saved. Their dashboard shows the notice anyway."""
    account = order.customer.user
    if order.status != Order.Status.READY_FOR_PICKUP or account is None:
        return
    if account.is_active and account.email and 'default' in mailers:
        transaction.on_commit(partial(_send_ready_email, order, account))


def _send_ready_email(order, account):
    balance = order.remaining_balance
    lines = [
        f'Hi {order.customer.first_name},',
        '',
        f'Your laundry order {order.order_number} is ready for pickup.',
        f'Balance to pay: ₱{balance:,.2f}' if balance else 'It is fully paid.',
        '',
        'Please bring your receipt. Sign in to LaundryTrack to see the details.',
    ]
    try:
        send_mail(
            f'Ready for pickup: {order.order_number}', '\n'.join(lines), None, [account.email]
        )
    except Exception:  # A mail problem must not stop staff from updating orders.
        logger.exception('Could not send the pickup email for %s', order.order_number)


def pickup_notices(request):
    """Template context: how many of a customer's orders are waiting for them."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated or is_shop_staff(user):
        return {}
    return {
        'ready_count': Order.objects.belonging_to(user)
        .filter(status=Order.Status.READY_FOR_PICKUP)
        .count()
    }
