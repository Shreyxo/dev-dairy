import mimetypes
import os
from urllib.parse import urljoin

from django.apps import apps
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.db.utils import OperationalError, ProgrammingError
from django.utils.deconstruct import deconstructible
from django.utils.encoding import filepath_to_uri


def _get_media_model():
    return apps.get_model('user', 'MediaFile')


def _ensure_media_table():
    """Create the MediaFile table on demand if deploy skipped migrate."""
    MediaFile = _get_media_model()
    table = MediaFile._meta.db_table
    if table not in connection.introspection.table_names():
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(MediaFile)
        recorder = MigrationRecorder(connection)
        recorder.ensure_schema()
        recorder.Migration.objects.get_or_create(app='user', name='0006_mediafile')


def _run_with_table(fn):
    try:
        return fn()
    except (OperationalError, ProgrammingError):
        _ensure_media_table()
        return fn()


@deconstructible
class DatabaseMediaStorage(Storage):
    """Store uploaded media in the database so uploads persist on read-only serverless hosts."""

    def _normalize(self, name):
        return name.replace('\\', '/').lstrip('/')

    def _disk_path(self, name):
        return os.path.join(str(settings.MEDIA_ROOT), self._normalize(name))

    def _open(self, name, mode='rb'):
        clean = self._normalize(name)
        MediaFile = _get_media_model()
        media = _run_with_table(lambda: MediaFile.objects.filter(name=clean).first())
        if media is not None:
            return ContentFile(bytes(media.data), name=clean)
        disk = self._disk_path(clean)
        if os.path.exists(disk):
            with open(disk, 'rb') as f:
                return ContentFile(f.read(), name=clean)
        raise FileNotFoundError(clean)

    def _save(self, name, content):
        clean = self._normalize(name)
        if hasattr(content, 'seek'):
            content.seek(0)
        raw = content.read()
        content_type = getattr(content, 'content_type', None) or mimetypes.guess_type(clean)[0] or 'application/octet-stream'
        MediaFile = _get_media_model()
        _run_with_table(
            lambda: MediaFile.objects.update_or_create(
                name=clean,
                defaults={'content_type': content_type, 'data': raw},
            )
        )
        return clean

    def exists(self, name):
        clean = self._normalize(name)
        MediaFile = _get_media_model()
        in_db = _run_with_table(lambda: MediaFile.objects.filter(name=clean).exists())
        return in_db or os.path.exists(self._disk_path(clean))

    def delete(self, name):
        if not name:
            return
        clean = self._normalize(name)
        MediaFile = _get_media_model()
        _run_with_table(lambda: MediaFile.objects.filter(name=clean).delete())

    def size(self, name):
        clean = self._normalize(name)
        MediaFile = _get_media_model()
        media = _run_with_table(lambda: MediaFile.objects.filter(name=clean).first())
        if media is not None:
            return len(media.data)
        disk = self._disk_path(clean)
        if os.path.exists(disk):
            return os.path.getsize(disk)
        raise FileNotFoundError(clean)

    def url(self, name):
        if not name:
            return ''
        base_url = settings.MEDIA_URL or '/media/'
        if not base_url.endswith('/'):
            base_url += '/'
        return urljoin(base_url, filepath_to_uri(self._normalize(name)))
