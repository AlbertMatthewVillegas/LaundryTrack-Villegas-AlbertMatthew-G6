"""Pages of the database admin. One set of views serves every table in `tables.py`."""
from django.contrib import messages
from django.contrib.admin.utils import NestedObjects
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts.roles import admin_required
from core.pagination import paginate

from .forms import FilterForm
from .history import (
    ADDITION,
    CHANGE,
    DELETION,
    changes_to,
    describe_changes,
    log_change,
    recent_changes,
)
from .tables import TABLES, get_table


@admin_required
def index(request):
    tables = [{'table': table, 'count': table.model.objects.count()} for table in TABLES.values()]
    return render(
        request, 'admin/index.html', {'tables': tables, 'changes': recent_changes()[:10]}
    )


def _sort(table, requested):
    """Only listed columns can be sorted. Returns the sort in use and the ordering for it."""
    if requested.removeprefix('-') not in table.columns:
        return '', ('-pk',)
    return requested, (requested, '-pk')


@admin_required
def record_list(request, slug):
    table = get_table(slug)
    form = FilterForm(request.GET, table=table)
    sort, ordering = _sort(table, request.GET.get('sort', ''))
    page = paginate(request, form.apply(table.records()).order_by(*ordering))
    headers = [
        {
            'label': table.label(name),
            'next_sort': f'-{name}' if sort == name else name,
            'direction': {name: 'ascending', f'-{name}': 'descending'}.get(sort, ''),
            'money': name in table.money,
        }
        for name in table.columns
    ]
    rows = [
        {'record': record, 'cells': [table.cell(record, name) for name in table.columns]}
        for record in page
    ]
    return render(
        request,
        'admin/record_list.html',
        {
            'table': table,
            'form': form,
            'page': page,
            'headers': headers,
            'rows': rows,
            'sort': sort,
            'filtered': any(request.GET.get(name) for name in form.fields),
        },
    )


@admin_required
def record_add(request, slug):
    return _edit(request, get_table(slug))


@admin_required
@transaction.atomic
def record_change(request, slug, pk):
    table = get_table(slug)
    # Lock the record while saving, so two people cannot overwrite each other halfway through.
    records = table.model.objects
    record = get_object_or_404(
        records.select_for_update() if request.method == 'POST' else records, pk=pk
    )
    if not table.can_change(request.user, record):
        raise PermissionDenied
    return _edit(request, table, record)


def _edit(request, table, record=None):
    # Read these first, because checking the form copies its values to the record.
    context = {'title': f'Add {table.singular}', 'table': table}
    if record:
        context.update(
            title=f'Edit {record}',
            record=record,
            facts=table.facts(record),
            links=table.links(record),
            can_delete=table.can_delete(request.user, record),
            changes=changes_to(record)[:10],
        )

    data = request.POST if request.method == 'POST' else None
    form = table.get_form(data, record, request.user)
    formset = table.get_formset(data, form.instance)
    forms = [form] if formset is None else [form, formset]
    # Check both, so every error shows at once.
    if data is not None and all([item.is_valid() for item in forms]):
        try:
            with transaction.atomic():
                saved = table.save(form, formset, request.user)
                changes = describe_changes(form, formset)
                if record is None:
                    log_change(request.user, saved, ADDITION)
                elif changes:
                    log_change(request.user, saved, CHANGE, changes)
        except ValidationError as error:  # The data changed after the check above.
            form.add_error(None, error)
        else:
            messages.success(request, f'{saved} was {"updated" if record else "added"}.')
            return redirect('admin:record_list', table.slug)

    context.update(form=form, formset=formset)
    if formset is not None:
        context['prices'] = formset.price_list()
    return render(request, 'admin/record_form.html', context)


def _count(records):
    """Describe records by type, such as "2 orders and 1 payment"."""
    counts = {}
    for record in records:
        counts.setdefault(record._meta, []).append(record)
    parts = [
        f'{len(group)} {meta.verbose_name if len(group) == 1 else meta.verbose_name_plural}'
        for meta, group in counts.items()
    ]
    return ' and '.join(filter(None, [', '.join(parts[:-1]), *parts[-1:]]))


@admin_required
def record_delete(request, slug, pk):
    table = get_table(slug)
    record = get_object_or_404(table.model, pk=pk)
    if not table.can_delete(request.user, record):
        raise PermissionDenied

    collector = NestedObjects(using=record._state.db)
    collector.collect([record])
    protected = collector.protected
    if request.method == 'POST' and not protected:
        try:
            with transaction.atomic():
                log_change(request.user, record, DELETION)
                name = str(record)
                record.delete()
        except ProtectedError as error:  # A record was added after the check above.
            protected = error.protected_objects
        else:
            messages.success(request, f'{name} was deleted.')
            return redirect('admin:record_list', table.slug)

    included = [
        item for group in collector.model_objs.values() for item in group if item != record
    ]
    detail = f'This also deletes {_count(included)}. ' if included else ''
    return render(
        request,
        'core/confirm_delete.html',
        {
            'title': f'Delete {record}?',
            'detail': f'{detail}You cannot undo it.',
            'blocked_reason': (
                f'This {table.singular} cannot be deleted while {_count(protected)} still '
                f'use{"s" if len(protected) == 1 else ""} it. Delete or change '
                f'{"that" if len(protected) == 1 else "those"} first.'
                if protected
                else ''
            ),
            'submit_label': f'Delete {table.singular}',
            'cancel_url': reverse('admin:record_change', args=[table.slug, record.pk]),
        },
        status=409 if protected and request.method == 'POST' else 200,
    )
