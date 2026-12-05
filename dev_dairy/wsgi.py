import os
from django.core.wsgi import get_wsgi_application
from django.core.management import call_command

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dev_dairy.settings')

application = get_wsgi_application()

try:
    call_command('migrate', verbosity=0, interactive=False)
except Exception:
    pass

try:
    from user.schema import ensure_user_schema
    ensure_user_schema()
except Exception:
    pass

app = application
