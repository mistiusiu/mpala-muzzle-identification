from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from muzzles.views import spa

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("muzzles.urls")),
    # Uploads and crops. At demo scale Django serves them itself; a public deployment would put
    # them behind the reverse proxy or object storage instead.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    re_path(r"^(?!api/|admin/|static/|media/).*$", spa),
]
