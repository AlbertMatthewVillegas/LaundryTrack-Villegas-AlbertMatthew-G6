from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from laundry.models import ZERO, Order, Payment
from laundry.reports import count_by_status

from .forms import (
    ProfileUserForm,
    RegistrationForm,
    StaffAccountCreateForm,
    StaffAccountUpdateForm,
    UserProfileForm,
)
from .models import User, UserProfile
from .roles import admin_required, is_shop_admin, is_shop_staff


def get_dashboard_url(user):
    if is_shop_admin(user):
        return 'admin_dashboard'
    if is_shop_staff(user):
        return 'staff_dashboard'
    return 'customer_dashboard'


class RoleBasedLoginView(LoginView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'You have signed in successfully.')
        return response

    def get_success_url(self):
        return self.get_redirect_url() or reverse(get_dashboard_url(self.request.user))


def register(request):
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Your account has been created successfully.')
            return redirect('customer_dashboard')
    else:
        form = RegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


@login_required
def profile(request):
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        user_form = ProfileUserForm(request.POST, instance=request.user)
        profile_form = UserProfileForm(request.POST, instance=user_profile)
        if user_form.is_valid() and profile_form.is_valid():
            with transaction.atomic():
                user_form.save()
                profile_form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile')
    else:
        user_form = ProfileUserForm(instance=request.user)
        profile_form = UserProfileForm(instance=user_profile)

    return render(
        request,
        'accounts/profile.html',
        {'user_form': user_form, 'profile_form': profile_form},
    )


@login_required
def dashboard(request):
    return redirect(get_dashboard_url(request.user))


def get_shop_overview():
    """Today's work, shown on both the Admin and Staff dashboards."""
    active = Order.objects.exclude(status=Order.Status.CLAIMED)
    return {
        'statuses': count_by_status(active)[:-1],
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
    return render(request, 'accounts/dashboard.html', context)


@login_required
def staff_dashboard(request):
    if is_shop_admin(request.user) or not is_shop_staff(request.user):
        return redirect(get_dashboard_url(request.user))
    return render(
        request, 'accounts/dashboard.html', {'dashboard_role': 'staff', **get_shop_overview()}
    )


@login_required
def customer_dashboard(request):
    """Landing page for accounts without a role. They cannot open shop records."""
    if is_shop_staff(request.user):
        return redirect(get_dashboard_url(request.user))
    return render(request, 'accounts/dashboard.html', {'dashboard_role': 'customer'})


# Staff accounts (Admin only)


def get_manageable_account(request, user_id):
    """Only a superuser may change another superuser, who can also open Django admin."""
    account = get_object_or_404(User, pk=user_id)
    if account.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    return account


@admin_required
def staff_account_list(request):
    accounts = User.objects.select_related('profile').order_by('-is_active', 'username')
    return render(request, 'accounts/staff_list.html', {'accounts': accounts})


def _render_account_form(request, form, title, submit_label):
    return render(
        request,
        'laundry/form.html',
        {
            'form': form,
            'title': title,
            'submit_label': submit_label,
            'cancel_url': reverse('staff_account_list'),
        },
    )


@admin_required
def staff_account_create(request):
    form = StaffAccountCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            account = form.save()
        messages.success(request, f'The account {account.username} was created.')
        return redirect('staff_account_list')
    return _render_account_form(request, form, 'Add staff account', 'Create account')


@admin_required
def staff_account_update(request, user_id):
    account = get_manageable_account(request, user_id)
    # Admins cannot remove their own access, so the shop always keeps one Admin.
    lock_role = account.is_superuser or account == request.user
    form = StaffAccountUpdateForm(request.POST or None, instance=account, lock_role=lock_role)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, f'The account {account.username} was updated.')
        return redirect('staff_account_list')
    return _render_account_form(request, form, f'Edit {account.username}', 'Save changes')


def _set_account_active(request, user_id, is_active):
    account = get_manageable_account(request, user_id)
    if account == request.user:
        messages.error(request, 'You cannot deactivate your own account.')
    else:
        account.is_active = is_active
        account.save(update_fields=('is_active',))
        messages.success(
            request,
            f'The account {account.username} was {"activated" if is_active else "deactivated"}.',
        )
    return redirect('staff_account_list')


@admin_required
@require_POST
def staff_account_deactivate(request, user_id):
    return _set_account_active(request, user_id, False)


@admin_required
@require_POST
def staff_account_activate(request, user_id):
    return _set_account_active(request, user_id, True)


@admin_required
def staff_password_reset(request, user_id):
    account = get_manageable_account(request, user_id)
    form = SetPasswordForm(account, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'The password for {account.username} was reset.')
        if account == request.user:  # Changing a password ends that user's sessions.
            return redirect('login')
        return redirect('staff_account_list')
    return _render_account_form(
        request, form, f'Reset password for {account.username}', 'Reset password'
    )
