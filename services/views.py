from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.roles import admin_required, is_shop_admin, staff_required

from .forms import ServiceTypeForm
from .models import ServiceType


@staff_required
def service_list(request):
    services = ServiceType.objects.all()
    if not is_shop_admin(request.user):
        services = services.filter(is_active=True)
    return render(
        request,
        'services/service_list.html',
        {'services': services.order_by('-is_active', 'name')},
    )


def _service_form(request, service, title, submit_label):
    form = ServiceTypeForm(request.POST or None, instance=service)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()
        messages.success(request, f'{saved.name} was saved.')
        return redirect('service_list')
    return render(
        request,
        'core/form.html',
        {
            'form': form,
            'title': title,
            'submit_label': submit_label,
            'cancel_url': reverse('service_list'),
        },
    )


@admin_required
def service_create(request):
    return _service_form(request, None, 'Add service', 'Add service')


@admin_required
def service_update(request, service_id):
    service = get_object_or_404(ServiceType, pk=service_id)
    return _service_form(request, service, 'Edit service', 'Save changes')


def _set_service_active(request, service_id, is_active):
    service = get_object_or_404(ServiceType, pk=service_id)
    service.is_active = is_active
    service.save(update_fields=('is_active', 'updated_at'))
    messages.success(
        request, f'{service.name} was {"activated" if is_active else "deactivated"}.'
    )
    return redirect('service_list')


@admin_required
@require_POST
def service_deactivate(request, service_id):
    return _set_service_active(request, service_id, False)


@admin_required
@require_POST
def service_activate(request, service_id):
    return _set_service_active(request, service_id, True)
