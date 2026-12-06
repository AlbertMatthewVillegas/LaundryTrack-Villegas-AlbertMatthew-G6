from django.core.management.color import no_style
from django.db import migrations


USER_COLUMNS = (
    'id',
    'password',
    'last_login',
    'is_superuser',
    'username',
    'first_name',
    'last_name',
    'email',
    'is_staff',
    'is_active',
    'date_joined',
)


def create_custom_user_table_and_copy_data(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    connection = schema_editor.connection
    database = connection.alias
    table_names = set(connection.introspection.table_names())

    if User._meta.db_table not in table_names:
        schema_editor.create_model(User)
        table_names.add(User._meta.db_table)

    if 'auth_user' not in table_names:
        return

    quoted_columns = ', '.join(connection.ops.quote_name(column) for column in USER_COLUMNS)
    with connection.cursor() as cursor:
        cursor.execute(
            f'SELECT {quoted_columns} FROM {connection.ops.quote_name("auth_user")}'
        )
        legacy_users = cursor.fetchall()

    users = [
        User(
            id=row[0],
            password=row[1],
            last_login=row[2],
            is_superuser=row[3],
            username=row[4],
            first_name=row[5],
            last_name=row[6],
            email=row[7],
            is_staff=row[8],
            is_active=row[9],
            date_joined=row[10],
            role='ADMIN' if row[3] else 'STAFF' if row[8] else None,
        )
        for row in legacy_users
    ]
    User.objects.using(database).bulk_create(users, ignore_conflicts=True)

    through_models = (
        ('auth_user_groups', User._meta.get_field('groups').remote_field.through, 'group_id'),
        (
            'auth_user_user_permissions',
            User._meta.get_field('user_permissions').remote_field.through,
            'permission_id',
        ),
    )
    with connection.cursor() as cursor:
        for legacy_table, through_model, foreign_key in through_models:
            if legacy_table not in table_names or through_model._meta.db_table not in table_names:
                continue
            cursor.execute(
                f'SELECT user_id, {connection.ops.quote_name(foreign_key)} '
                f'FROM {connection.ops.quote_name(legacy_table)}'
            )
            relations = cursor.fetchall()
            through_model.objects.using(database).bulk_create(
                [
                    through_model(user_id=user_id, **{foreign_key: related_id})
                    for user_id, related_id in relations
                ],
                ignore_conflicts=True,
            )

    sequence_sql = connection.ops.sequence_reset_sql(no_style(), [User])
    with connection.cursor() as cursor:
        for sql in sequence_sql:
            cursor.execute(sql)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_custom_user_table_and_copy_data, migrations.RunPython.noop),
    ]
