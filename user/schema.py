import sys
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder

_SCHEMA_READY = False


def ensure_user_schema(force=False):
    """Idempotently ensure MediaFile, Follow, and User columns exist if deploy skipped migrate."""
    global _SCHEMA_READY
    if _SCHEMA_READY and not force:
        return

    from user.models import User, Follow, MediaFile

    existing_tables = set(connection.introspection.table_names())
    recorder = MigrationRecorder(connection)
    recorder.ensure_schema()

    if MediaFile._meta.db_table not in existing_tables:
        with connection.schema_editor() as editor:
            editor.create_model(MediaFile)
    recorder.Migration.objects.get_or_create(app='user', name='0006_mediafile')

    user_table = User._meta.db_table
    if user_table in existing_tables:
        with connection.cursor() as cursor:
            cols = {col.name for col in connection.introspection.get_table_description(cursor, user_table)}
        for field_name in ('is_verified', 'is_admin'):
            if field_name not in cols:
                with connection.schema_editor() as editor:
                    editor.add_field(User, User._meta.get_field(field_name))

    if Follow._meta.db_table not in existing_tables:
        with connection.schema_editor() as editor:
            editor.create_model(Follow)

    recorder.Migration.objects.get_or_create(app='user', name='0007_user_is_verified_follow')
    if user_table in existing_tables:
        User.objects.filter(email__iexact='weblog-admin@gmail.com').update(is_admin=True, is_verified=True)
    recorder.Migration.objects.get_or_create(app='user', name='0008_user_is_admin')

    _SCHEMA_READY = True


class EnsureSchemaMiddleware:
    """Ensure DB schema migrations 0006-0008 are applied once per worker."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if 'test' not in sys.argv:
            try:
                ensure_user_schema()
            except Exception:
                pass
        return self.get_response(request)
