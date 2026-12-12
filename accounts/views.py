from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import ProfileUserForm, RegistrationForm, UserProfileForm
from .models import UserProfile


def get_dashboard_url(user):
    if user.is_superuser:
        return 'admin_dashboard'
    if user.is_staff:
        return 'staff_dashboard'
    return 'customer_dashboard'


class RoleBasedLoginView(LoginView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'You have signed in successfully.')
        return response

    def get_success_url(self):
        return reverse(get_dashboard_url(self.request.user))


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


@login_required(login_url='login')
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


@login_required(login_url='login')
def dashboard(request):
    return redirect(get_dashboard_url(request.user))


@login_required(login_url='login')
def admin_dashboard(request):
    if not request.user.is_superuser:
        return redirect(get_dashboard_url(request.user))
    return render(request, 'accounts/dashboard.html', {'dashboard_role': 'admin'})


@login_required(login_url='login')
def customer_dashboard(request):
    if request.user.is_staff:
        return redirect(get_dashboard_url(request.user))
    return render(request, 'accounts/dashboard.html', {'dashboard_role': 'customer'})


@login_required(login_url='login')
def staff_dashboard(request):
    if request.user.is_superuser or not request.user.is_staff:
        return redirect(get_dashboard_url(request.user))
    return render(request, 'accounts/dashboard.html', {'dashboard_role': 'staff'})


def staff_account_list(request):
    pass


def staff_account_create(request):
    pass


def staff_account_update(request, user_id):
    pass


def staff_account_deactivate(request, user_id):
    pass


def staff_password_reset(request, user_id):
    pass
