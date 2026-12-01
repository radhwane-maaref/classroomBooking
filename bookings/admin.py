from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "resource_type",
        "classroom",
        "gadget",
        "professor",
        "booking_date",
        "start_time",
        "end_time",
        "status",
    )
    list_filter = ("resource_type", "status", "booking_date")
    search_fields = (
        "purpose",
        "professor__username",
        "professor__last_name",
        "classroom__code",
        "gadget__inventory_code",
    )

