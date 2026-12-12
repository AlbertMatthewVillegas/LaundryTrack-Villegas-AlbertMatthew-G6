"""Admin reports (FR-8). Each view shows one table and can export it as CSV."""
from datetime import timedelta

from django.shortcuts import render
from django.utils import timezone

from accounts.roles import admin_required
from core.dates import DateRangeForm

from . import services
from .exports import csv_response, wants_csv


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


@admin_required
def daily_sales_report(request):
    today = timezone.localdate()
    form, start, end = get_range(request, today - timedelta(days=29), today)

    rows = services.daily_sales(start, end)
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


@admin_required
def monthly_sales_report(request):
    today = timezone.localdate()
    form, start, end = get_range(request, today.replace(month=1, day=1), today)

    rows = services.monthly_sales(start, end)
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
    orders = services.unpaid_orders(start, end)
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
    orders = services.unclaimed_orders(start, end)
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


@admin_required
def workload_report(request):
    form, start, end = get_range(request)
    statuses, overdue = services.workload(start, end)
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
