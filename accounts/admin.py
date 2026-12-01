from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "department", "is_active")
    list_filter = ("role", "is_active", "department")
    search_fields = ("username", "email", "first_name", "last_name", "department")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("University Profile", {"fields": ("role", "department")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("University Profile", {"fields": ("email", "first_name", "last_name", "role", "department")}),
    )

