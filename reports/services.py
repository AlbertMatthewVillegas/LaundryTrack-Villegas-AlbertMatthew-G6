"""Report calculations (FR-8). Each function takes optional start and end dates."""
from collections import defaultdict

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

from core.dates import filter_dates
from core.money import ZERO, round_money
from orders.models import Order, OrderItem
from payments.models import Payment


def daily_sales(start, end):
    """One row per day that had a payment or a new order, newest first."""
    days = defaultdict(lambda: {'payments': ZERO, 'orders': 0, 'weight': ZERO})
    payments = filter_dates(Payment.objects, 'payment_date', start, end)
    for row in (
        payments.annotate(day=TruncDate('payment_date'))
        .order_by()
        .values('day')
        .annotate(total=Sum('amount_paid'))
    ):
        days[row['day']]['payments'] = row['total']
    orders = filter_dates(Order.objects, 'date_received', start, end)
    for row in (
        orders.annotate(day=TruncDate('date_received'))
        .order_by()
        .values('day')
        .annotate(count=Count('pk'), weight=Sum('total_weight'))
    ):
        days[row['day']].update(orders=row['count'], weight=row['weight'])

    return [{'day': day, **days[day]} for day in sorted(days, reverse=True)]


def split_payment(amount, items):
    """Divide a payment over an order's items by subtotal, to the exact centavo."""
    remaining_amount = amount
    remaining_total = sum(item.subtotal for item in items)
    for item in items:
        if not remaining_total:
            break
        share = round_money(remaining_amount * item.subtotal / remaining_total)
        yield item.service.name, share
        remaining_amount -= share
        remaining_total -= item.subtotal


def _empty_month():
    return {
        'payments': ZERO,
        'orders': 0,
        'weight': ZERO,
        'services': defaultdict(lambda: {'payments': ZERO, 'orders': 0, 'weight': ZERO}),
    }


def monthly_sales(start, end):
    """One row per month, newest first, each with a breakdown by service."""
    months = defaultdict(_empty_month)

    payments = filter_dates(Payment.objects, 'payment_date', start, end)
    for payment in payments.select_related('order').prefetch_related('order__items__service'):
        month = months[timezone.localtime(payment.payment_date).date().replace(day=1)]
        month['payments'] += payment.amount_paid
        for service, share in split_payment(payment.amount_paid, payment.order.items.all()):
            month['services'][service]['payments'] += share

    orders = filter_dates(Order.objects, 'date_received', start, end)
    for row in (
        orders.annotate(month=TruncMonth('date_received'))
        .order_by()
        .values('month')
        .annotate(count=Count('pk'), weight=Sum('total_weight'))
    ):
        months[timezone.localtime(row['month']).date()].update(
            orders=row['count'], weight=row['weight']
        )
    items = filter_dates(OrderItem.objects, 'order__date_received', start, end)
    for row in (
        items.annotate(month=TruncMonth('order__date_received'))
        .order_by()
        .values('month', 'service__name')
        .annotate(count=Count('order', distinct=True), kilos=Sum('weight'))
    ):
        month = months[timezone.localtime(row['month']).date()]
        month['services'][row['service__name']].update(orders=row['count'], weight=row['kilos'])

    return [
        {
            **months[month],
            'month': month,
            'services': sorted(
                ({'name': name, **values} for name, values in months[month]['services'].items()),
                key=lambda service: (-service['payments'], -service['weight'], service['name']),
            ),
        }
        for month in sorted(months, reverse=True)
    ]


def unpaid_orders(start, end):
    orders = Order.objects.unpaid().with_balance().select_related('customer')
    return filter_dates(orders, 'date_received', start, end).order_by('date_received')


def unclaimed_orders(start, end):
    """Orders waiting for pickup, longest wait first, each with `days_waiting`."""
    orders = (
        Order.objects.filter(status=Order.Status.READY_FOR_PICKUP)
        .with_balance()
        .with_ready_since()
        .select_related('customer')
    )
    orders = list(filter_dates(orders, 'date_received', start, end).order_by('ready_since'))
    for order in orders:
        order.days_waiting = days_since(order.ready_since)
    return orders


def workload(start, end):
    """Return the number of orders in each status, and the overdue orders."""
    orders = filter_dates(Order.objects.all(), 'date_received', start, end)
    overdue = list(orders.overdue().select_related('customer').order_by('due_date'))
    for order in overdue:
        order.days_overdue = days_since(order.due_date)
    return orders.count_by_status(), overdue


def days_since(moment):
    return (timezone.localdate() - timezone.localtime(moment).date()).days
