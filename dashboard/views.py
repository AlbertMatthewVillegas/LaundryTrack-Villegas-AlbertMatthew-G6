from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.roles import get_dashboard_url, is_shop_admin, is_shop_staff
from core.money import ZERO
from orders.models import Order
from payments.models import Payment


@login_required
def dashboard(request):
    return redirect(get_dashboard_url(request.user))


def get_shop_overview():
    """Today's work, shown on both the Admin and Staff dashboards."""
    active = Order.objects.exclude(status=Order.Status.CLAIMED)
    return {
        'statuses': active.count_by_status()[:-1],
        'overdue_count': active.overdue().count(),
        'unpaid_count': Order.objects.unpaid().count(),
        'due_orders': active.select_related('customer').order_by('due_date')[:8],
    }


@login_required
def admin_dashboard(request):
    if not is_shop_admin(request.user):
        return redirect(get_dashboard_url(request.user))
    today = timezone.localdate()
    context = {
        'dashboard_role': 'admin',
        **get_shop_overview(),
        'sales_today': Payment.objects.filter(payment_date__date=today).aggregate(
            total=Sum('amount_paid')
        )['total'] or ZERO,
        'orders_today': Order.objects.filter(date_received__date=today).count(),
    }
    return render(request, 'dashboard/dashboard.html', context)


@login_required
def staff_dashboard(request):
    if is_shop_admin(request.user) or not is_shop_staff(request.user):
        return redirect(get_dashboard_url(request.user))
    return render(
        request, 'dashboard/dashboard.html', {'dashboard_role': 'staff', **get_shop_overview()}
    )


@login_required
def customer_dashboard(request):
    """Landing page for accounts without a role. They cannot open shop records."""
    if is_shop_staff(request.user):
        return redirect(get_dashboard_url(request.user))
    return render(request, 'dashboard/dashboard.html', {'dashboard_role': 'customer'})
