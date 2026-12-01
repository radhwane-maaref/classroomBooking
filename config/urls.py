"""
Root URL configuration for University Classroom & Gadget Booking System.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("resources/", include("resources.urls")),
    path("", include("bookings.urls")),
]

