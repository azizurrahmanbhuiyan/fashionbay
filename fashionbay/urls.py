from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "FashionBay admin"
admin.site.site_title = "FashionBay admin"
admin.site.index_title = "Manage products, photos, prices and orders"

urlpatterns = [
    path("manage/", admin.site.urls),
    path("", include("shop.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
