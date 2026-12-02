from django.contrib import admin

from .models import Classroom, Gadget


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "building", "room_type", "capacity", "is_operational", "is_deleted")
    list_filter = ("room_type", "building", "is_operational", "is_deleted")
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
        "condition_status",
        "is_deleted",
    )
    list_filter = ("category", "condition_status", "assigned_classroom", "is_deleted")
    search_fields = ("inventory_code", "name", "brand_model", "storage_location", "assigned_classroom__code")

    def get_queryset(self, request):
        return Gadget.all_objects.select_related("assigned_classroom").all()

