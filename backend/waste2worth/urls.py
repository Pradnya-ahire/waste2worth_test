"""Project URL configuration."""

from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('django-admin/', admin.site.urls),

    # Existing modules
    path('', include('accounts.urls')),
    path('customers/', include('customers.urls')),

    # New modules
    path('hubs/', include('hubs.urls')),
    path('collectors/', include('collectors.urls')),
    path('admin-panel/', include('adminpanel.urls')),
]

# Serve uploaded media files during development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)