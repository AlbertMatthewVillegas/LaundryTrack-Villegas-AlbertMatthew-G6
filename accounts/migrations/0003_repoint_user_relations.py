import django.db.models.deletion
from django.db import migrations, models


def _repoint_legacy_user_relation(apps, schema_editor, app_label, model_name, field_name, one_to_one=False):
    model = apps.get_model(app_label, model_name)
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(
            cursor,
            model._meta.db_table,
        )

    has_legacy_user_reference = any(
        (constraint.get('foreign_key') or (None,))[0] == 'auth_user'
        and constraint.get('columns') == [f'{field_name}_id']
        for constraint in constraints.values()
    )
    if not has_legacy_user_reference:
        return

    field_class = models.OneToOneField if one_to_one else models.ForeignKey
    old_field = field_class(
        on_delete=django.db.models.deletion.CASCADE,
        to='auth.user',
    )
    old_field.set_attributes_from_name(field_name)
    old_field.model = model
    schema_editor.alter_field(
        model,
        old_field,
        model._meta.get_field(field_name),
        strict=True,
    )


def repoint_legacy_user_relations(apps, schema_editor):
    _repoint_legacy_user_relation(
        apps,
        schema_editor,
        'accounts',
        'UserProfile',
        'user',
        one_to_one=True,
    )
    _repoint_legacy_user_relation(apps, schema_editor, 'admin', 'LogEntry', 'user')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_migrate_existing_users'),
        ('admin', '0003_logentry_add_action_flag_choices'),
    ]

    operations = [
        migrations.RunPython(repoint_legacy_user_relations, migrations.RunPython.noop),
    ]
