"""
URL configuration for dev_dairy project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.urls import path, include
from django.contrib import admin
from django.conf import settings
from django.http import Http404, HttpResponse
from django.views.static import serve as static_serve

from dev_dairy.storage import _get_media_model, _run_with_table


SAFE_INLINE_IMAGE_TYPES = frozenset({'image/jpeg', 'image/png', 'image/gif', 'image/webp'})


def serve_media(request, path):
    """Serve media files from database storage with disk fallback."""
    clean = path.lstrip('/').replace('\\', '/')
    if not clean or '..' in clean.split('/'):
        raise Http404('Media file not found')

    MediaFile = _get_media_model()
    media = _run_with_table(lambda: MediaFile.objects.filter(name=clean).first())
    if media is not None:
        content_type = (media.content_type or '').split(';')[0].strip().lower()
        if content_type in SAFE_INLINE_IMAGE_TYPES:
            resp = HttpResponse(bytes(media.data), content_type=content_type)
        else:
            resp = HttpResponse(bytes(media.data), content_type='application/octet-stream')
            resp['Content-Disposition'] = 'attachment'
        resp['X-Content-Type-Options'] = 'nosniff'
        resp['Cache-Control'] = 'public, max-age=86400'
        return resp

    resp = static_serve(request, clean, document_root=settings.MEDIA_ROOT)
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('user.urls')),
    path('blog/', include('blog.urls')),
    path('media/<path:path>', serve_media, name='serve_media'),
]
