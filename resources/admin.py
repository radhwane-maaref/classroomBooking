from django.contrib import admin

from .models import Classroom, Gadget


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "room_type", "capacity", "status", "is_operational", "is_deleted")
    list_filter = ("room_type", "status", "is_operational", "is_deleted")
    search_fields = ("code", "name", "building")

    def get_queryset(self, request):
        return Classroom.all_objects.all()


@admin.register(Gadget)
class GadgetAdmin(admin.ModelAdmin):
    list_display = (
        "inventory_code",
        "name",
        "category",
        "brand_model",
        "assigned_classroom",
        "status",
        "condition_status",
        "is_deleted",
    )
    list_filter = ("category", "status", "condition_status", "assigned_classroom", "is_deleted")
    search_fields = ("inventory_code", "name", "brand_model", "storage_location", "assigned_classroom__code")

    def get_queryset(self, request):
        return Gadget.all_objects.select_related("assigned_classroom").all()

