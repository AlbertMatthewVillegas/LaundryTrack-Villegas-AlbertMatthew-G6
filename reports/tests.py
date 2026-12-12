import csv
import io
from datetime import datetime, timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from core.testing import ShopTestCase
from customers.models import Customer
from orders.models import Order, OrderItem
from orders.services import change_status, claim_order

Status = Order.Status


class ReportTests(ShopTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def at(self, year, month, day, hour=12):
        return timezone.make_aware(datetime(year, month, day, hour))

    def report(self, name, **params):
        return self.client.get(reverse(name), params).context

    def export(self, name, **params):
        response = self.client.get(reverse(name), {**params, 'export': 'csv'})
        self.assertIn('attachment', response['Content-Disposition'])
        return list(csv.reader(io.StringIO(response.content.decode('utf-8-sig'))))

    def test_daily_sales(self):
        first = self.make_order('2.00', received=self.at(2026, 3, 1))
        self.make_order('3.00', received=self.at(2026, 3, 1))
        # 1:00 AM in Manila is still the previous day in UTC.
        self.pay(first, '20.00', self.at(2026, 3, 1, 1))
        self.pay(first, '10.00', self.at(2026, 3, 1, 23))
        self.pay(first, '5.00', self.at(2026, 3, 2))
        dates = {'date_from': '2026-03-01', 'date_to': '2026-03-02'}
        context = self.report('daily_sales_report', **dates)
        later, day = context['rows']
        self.assertEqual((day['payments'], day['orders'], day['weight']),
                         (Decimal('30.00'), 2, Decimal('5.00')))
        self.assertEqual((later['payments'], later['orders']), (Decimal('5.00'), 0))
        self.assertEqual(context['totals']['payments'], Decimal('35.00'))
        self.assertEqual(self.export('daily_sales_report', **dates)[2],
                         ['2026-03-01', '30.00', '2', '5.00'])
        only = self.report('daily_sales_report', date_from='2026-03-02', date_to='2026-03-02')
        self.assertEqual(len(only['rows']), 1)

    def test_monthly_sales_breakdown_adds_up_to_payments(self):
        order = self.make_order('1.00', received=self.at(2026, 3, 31))  # 35.00
        OrderItem.objects.create(
            order=order, service=self.dry, description='towels', weight='1.00'  # 20.00
        )
        self.pay(order, '10.00', self.at(2026, 3, 31, 1))
        self.pay(order, '45.00', self.at(2026, 4, 1, 1))
        dates = {'date_from': '2026-03-01', 'date_to': '2026-04-30'}
        april, march = self.report('monthly_sales_report', **dates)['rows']
        self.assertEqual((march['month'].month, march['payments'], march['orders'], march['weight']),
                         (3, Decimal('10.00'), 1, Decimal('2.00')))
        self.assertEqual((april['month'].month, april['payments'], april['orders']),
                         (4, Decimal('45.00'), 0))
        self.assertEqual(
            [(s['name'], s['payments'], s['orders']) for s in march['services']],
            [('Wash and Fold', Decimal('6.36'), 1), ('Dry Only', Decimal('3.64'), 1)],
        )
        for month in (march, april):
            self.assertEqual(sum(s['payments'] for s in month['services']), month['payments'])
        self.assertEqual(self.export('monthly_sales_report', **dates)[1],
                         ['2026-04', 'All services', '45.00', '0', '0.00'])

    def test_unpaid_report(self):
        paid, partial = self.make_order(), self.make_order()
        self.pay(paid, '70.00')
        self.pay(partial, '15.00')
        self.pay(partial, '5.00')
        context = self.report('unpaid_orders_report')
        self.assertEqual([(o.pk, o.balance) for o in context['orders']],
                         [(partial.pk, Decimal('50.00'))])
        self.assertEqual(context['total'], Decimal('50.00'))
        self.assertEqual(self.export('unpaid_orders_report')[1][-1], '50.00')
        self.assertFalse(self.report('unpaid_orders_report', date_to='2020-01-01')['orders'])

    def test_unclaimed_report_counts_days_since_ready(self):
        ready, claimed = self.make_order(), self.make_order()
        self.make_order()
        for order in (ready, claimed):
            change_status(order, Status.READY_FOR_PICKUP, self.staff)
        claim_order(claimed, self.staff, 'Ana')
        ready.status_history.filter(new_status=Status.READY_FOR_PICKUP).update(
            changed_at=timezone.now() - timedelta(days=4)
        )
        orders = self.report('unclaimed_orders_report')['orders']
        self.assertEqual([(o.pk, o.days_waiting) for o in orders], [(ready.pk, 4)])
        self.assertEqual(self.export('unclaimed_orders_report')[1][4], '4')

    def test_workload_report(self):
        late = self.make_order(due=timezone.now() - timedelta(days=2))
        change_status(self.make_order(), Status.DRYING, self.staff)
        context = self.report('workload_report')
        counts = {row['value']: row['count'] for row in context['statuses']}
        self.assertEqual(counts, {**dict.fromkeys(Status.values, 0), 'RECEIVED': 1, 'DRYING': 1})
        self.assertEqual(context['overdue'], [late])
        self.assertEqual(self.export('workload_report')[-1], ['Overdue', '1'])

    def test_reversed_dates_show_an_error(self):
        response = self.client.get(
            reverse('daily_sales_report'), {'date_from': '2026-03-02', 'date_to': '2026-03-01'}
        )
        self.assertContains(response, 'The end date is before the start date.')

    def test_csv_text_cannot_run_as_a_formula(self):
        bad = Customer.objects.create(first_name='=1+1', last_name='X', contact_number='5550100')
        self.make_order(customer=bad)
        self.assertEqual(self.export('unpaid_orders_report')[1][1], "'=1+1 X")
