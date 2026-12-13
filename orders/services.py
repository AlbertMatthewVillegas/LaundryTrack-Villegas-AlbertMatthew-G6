"""Order actions that change several records together. Views call these, not the models."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Order
from .notifications import notify_if_ready


@transaction.atomic
def create_order(form, formset, user):
    """Save a validated order with its items, and start its status history."""
    order = form.save()
    formset.save()
    log_creation(order, user)
    return order


def log_creation(order, user):
    return order.status_history.create(new_status=order.status, changed_by=user)


@transaction.atomic
def update_order(form, formset):
    """Save a validated edit. Saving the items recomputes the order's totals."""
    order = form.save()
    formset.save()
    return order


def change_status(order, new_status, user, remarks=''):
    """Move the order to another status and log it. Claiming goes through `claim_order`."""
    if new_status == Order.Status.CLAIMED:
        raise ValidationError('Use the claim form to mark an order as Claimed.')
    _set_status(order, new_status, user, remarks)


def claim_order(order, user, claimed_by_name, remarks=''):
    """Mark the order as Claimed, recording when and by whom it was picked up."""
    _set_status(
        order,
        Order.Status.CLAIMED,
        user,
        remarks,
        date_claimed=timezone.now(),
        claimed_by_name=claimed_by_name,
    )


@transaction.atomic
def _set_status(order, new_status, user, remarks, **changes):
    if new_status not in Order.Status.values:
        raise ValidationError('Choose a valid status.')
    # Lock the row so two staff members cannot log conflicting changes.
    old_status = Order.objects.select_for_update().get(pk=order.pk).status
    if old_status == Order.Status.CLAIMED:
        raise ValidationError('This order is already claimed, so its status is final.')
    if old_status == new_status:
        raise ValidationError(f'This order is already {Order.Status(new_status).label}.')
    order.status = new_status
    for field, value in changes.items():
        setattr(order, field, value)
    order.save(update_fields=('status', 'updated_at', *changes))
    order.status_history.create(
        old_status=old_status,
        new_status=new_status,
        changed_by=user,
        remarks=remarks,
    )
    notify_if_ready(order)


@transaction.atomic
def save_order_record(form, formset, user):
    """Save an order from the database admin, which may set any status, even after claiming.

    Claim details and the status history are kept in step with the status.
    """
    order = form.instance
    old_status = None if order._state.adding else form.initial['status']
    if not order.is_claimed:
        order.date_claimed = None
        order.claimed_by_name = ''
    elif not order.date_claimed:
        order.date_claimed = timezone.now()
    form.save()
    formset.save()
    if order.status != old_status:
        order.status_history.create(
            old_status=old_status,
            new_status=order.status,
            changed_by=user,
            remarks='Changed in the database admin' if old_status else '',
        )
        notify_if_ready(order)
    return order
