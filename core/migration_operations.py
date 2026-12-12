"""Support for the split of the original `laundry` app into one app per area."""
from django.db import migrations

LEGACY_APP = 'laundry'


class CreateOrAdoptModel(migrations.CreateModel):
    """Create a table, or rename the one the `laundry` app made, so its rows are kept.

    A new database gets a normal CREATE TABLE. A database from before the split already has
    `laundry_<model>`, with the same columns, and only needs the new name.
    """

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        model = to_state.apps.get_model(app_label, self.name)
        if not self.allow_migrate_model(schema_editor.connection.alias, model):
            return
        connection = schema_editor.connection
        legacy_table = f'{LEGACY_APP}_{self.name_lower}'
        if legacy_table not in connection.introspection.table_names():
            super().database_forwards(app_label, schema_editor, from_state, to_state)
            return

        schema_editor.alter_db_table(model, legacy_table, model._meta.db_table)
        # Keep the permissions and Django admin log entries that point to this model.
        ContentType = to_state.apps.get_model('contenttypes', 'ContentType')
        ContentType.objects.using(connection.alias).filter(
            app_label=LEGACY_APP, model=self.name_lower
        ).update(app_label=app_label)
