"""Log of changes made in the database admin, kept in Django's `django_admin_log` table."""
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.contenttypes.models import ContentType


def log_change(user, record, action, message=''):
    return LogEntry.objects.create(
        user=user,
        content_type=ContentType.objects.get_for_model(record),
        object_id=str(record.pk),
        object_repr=str(record)[:200],
        action_flag=action,
        change_message=message,
    )


def describe_changes(form, formset):
    """Name the fields that changed, such as "Status, Due date, Items"."""
    labels = [str(form[name].label) for name in form.changed_data]
    if formset is not None and formset.has_changed():
        labels.append('Items')
    return ', '.join(labels)


def changes_to(record):
    return LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(record), object_id=str(record.pk)
    ).select_related('user')


def recent_changes():
    return LogEntry.objects.select_related('user', 'content_type')


__all__ = (
    'ADDITION', 'CHANGE', 'DELETION', 'changes_to', 'describe_changes', 'log_change',
    'recent_changes',
)
