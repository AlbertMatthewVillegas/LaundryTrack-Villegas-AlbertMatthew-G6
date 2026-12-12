"""Admin reports (FR-8). Each view builds one table and can export it as CSV."""
import csv
from collections import defaultdict
from datetime import timedelta
from decimal import ROUND_HALF_UP

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.roles import admin_required

from .forms import DateRangeForm, filter_dates
from .models import CENT, ZERO, Order, OrderItem, Payment


def get_range(request, default_from=None, default_to=None):
    """Return the filter form and its dates, using the defaults until it is submitted."""
    if 'date_from' not in request.GET and 'date_to' not in request.GET:
        return (
            DateRangeForm(initial={'date_from': default_from, 'date_to': default_to}),
            default_from,
            default_to,
        )
    form = DateRangeForm(request.GET)
    if form.is_valid():
        return form, form.cleaned_data['date_from'], form.cleaned_data['date_to']
    return form, default_from, default_to


def csv_response(name, header, rows):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{name}-{timezone.localdate()}.csv"'
    response.write('﻿')  # Lets Excel read names such as "Peña" correctly.
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(value) for value in row])
    return response


def safe_cell(value):
    """Stop spreadsheet apps from running text such as a customer name as a formula."""
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return f"'{value}"
    return value


def wants_csv(request):
    return request.GET.get('export') == 'csv'


def days_since(moment):
    return (timezone.localdate() - timezone.localtime(moment).date()).days


@admin_required
def daily_sales_report(request):
    today = timezone.localdate()
    form, start, end = get_range(request, today - timedelta(days=29), today)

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

    rows = [{'day': day, **days[day]} for day in sorted(days, reverse=True)]
    if wants_csv(request):
        return csv_response(
            'daily-sales',
            ['Date', 'Payments received', 'Orders received', 'Kilograms received'],
            [[row['day'], row['payments'], row['orders'], row['weight']] for row in rows],
        )
    totals = {key: sum(row[key] for row in rows) for key in ('payments', 'orders', 'weight')}
    return render(
        request, 'reports/daily_sales.html', {'form': form, 'rows': rows, 'totals': totals}
    )


def split_payment(amount, items):
    """Divide a payment over an order's items by subtotal, to the exact centavo."""
    remaining_amount = amount
    remaining_total = sum(item.subtotal for item in items)
    for item in items:
        if not remaining_total:
            break
        share = (remaining_amount * item.subtotal / remaining_total).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        yield item.service.name, share
        remaining_amount -= share
        remaining_total -= item.subtotal


@admin_required
def monthly_sales_report(request):
    today = timezone.localdate()
    form, start, end = get_range(request, today.replace(month=1, day=1), today)

    def empty_month():
        return {
            'payments': ZERO,
            'orders': 0,
            'weight': ZERO,
            'services': defaultdict(lambda: {'payments': ZERO, 'orders': 0, 'weight': ZERO}),
        }

    months = defaultdict(empty_month)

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

    rows = [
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
    if wants_csv(request):
        lines = []
        for row in rows:
            label = row['month'].strftime('%Y-%m')
            lines.append([label, 'All services', row['payments'], row['orders'], row['weight']])
            lines += [
                [label, service['name'], service['payments'], service['orders'], service['weight']]
                for service in row['services']
            ]
        return csv_response(
            'monthly-sales',
            ['Month', 'Service', 'Payments received', 'Orders received', 'Kilograms received'],
            lines,
        )
    return render(
        request,
        'reports/monthly_sales.html',
        {'form': form, 'rows': rows, 'total': sum(row['payments'] for row in rows)},
    )


@admin_required
def unpaid_orders_report(request):
    form, start, end = get_range(request)
    orders = Order.objects.unpaid().with_balance().select_related('customer')
    orders = filter_dates(orders, 'date_received', start, end).order_by('date_received')
    if wants_csv(request):
        return csv_response(
            'unpaid-orders',
            ['Order number', 'Customer', 'Contact number', 'Date received', 'Status',
             'Payment status', 'Total', 'Paid', 'Balance'],
            [
                [
                    order.order_number,
                    str(order.customer),
                    order.customer.contact_number,
                    timezone.localtime(order.date_received).date(),
                    order.get_status_display(),
                    order.get_payment_status_display(),
                    order.total_amount,
                    order.paid,
                    order.balance,
                ]
                for order in orders
            ],
        )
    return render(
        request,
        'reports/unpaid_orders.html',
        {'form': form, 'orders': orders, 'total': sum(order.balance for order in orders)},
    )


@admin_required
def unclaimed_orders_report(request):
    form, start, end = get_range(request)
    orders = (
        Order.objects.filter(status=Order.Status.READY_FOR_PICKUP)
        .with_balance()
        .with_ready_since()
        .select_related('customer')
    )
    orders = list(filter_dates(orders, 'date_received', start, end).order_by('ready_since'))
    for order in orders:
        order.days_waiting = days_since(order.ready_since)
    if wants_csv(request):
        return csv_response(
            'unclaimed-orders',
            ['Order number', 'Customer', 'Contact number', 'Ready since', 'Days waiting',
             'Balance'],
            [
                [
                    order.order_number,
                    str(order.customer),
                    order.customer.contact_number,
                    timezone.localtime(order.ready_since).date(),
                    order.days_waiting,
                    order.balance,
                ]
                for order in orders
            ],
        )
    return render(request, 'reports/unclaimed_orders.html', {'form': form, 'orders': orders})


def count_by_status(orders):
    counts = dict(orders.order_by().values_list('status').annotate(Count('pk')))
    return [
        {'value': value, 'label': label, 'count': counts.get(value, 0)}
        for value, label in Order.Status.choices
    ]


@admin_required
def workload_report(request):
    form, start, end = get_range(request)
    orders = filter_dates(Order.objects.all(), 'date_received', start, end)
    statuses = count_by_status(orders)
    overdue = list(orders.overdue().select_related('customer').order_by('due_date'))
    for order in overdue:
        order.days_overdue = days_since(order.due_date)
    if wants_csv(request):
        return csv_response(
            'workload',
            ['Status', 'Orders'],
            [[row['label'], row['count']] for row in statuses] + [['Overdue', len(overdue)]],
        )
    return render(
        request,
        'reports/workload.html',
        {
            'form': form,
            'statuses': statuses,
            'overdue': overdue,
            'busiest': max(row['count'] for row in statuses) or 1,
        },
    )
