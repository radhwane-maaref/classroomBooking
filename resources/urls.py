from django.urls import path

from .api_views import (
    ClassroomApiDetailView,
    ClassroomApiListCreateView,
    ClassroomApiRestoreView,
    MaterialApiDetailView,
    MaterialApiListCreateView,
    MaterialApiRestoreView,
)
from .views import (
    AdminResourceManageView,
    ArchivedResourcesView,
    ClassroomCreateView,
    ClassroomDetailView,
    ClassroomListView,
    ClassroomRestoreView,
    ClassroomSoftDeleteView,
    ClassroomUpdateView,
    GadgetCreateView,
    GadgetDetailView,
    GadgetListView,
    GadgetRestoreView,
    GadgetSoftDeleteView,
    GadgetUpdateView,
)

app_name = "resources"

urlpatterns = [
    path("manage/", AdminResourceManageView.as_view(), name="admin_manage"),
    path("classrooms/", ClassroomListView.as_view(), name="classroom_list"),
    path("classrooms/add/", ClassroomCreateView.as_view(), name="classroom_add"),
    path("classrooms/<int:pk>/", ClassroomDetailView.as_view(), name="classroom_detail"),
    path("classrooms/<int:pk>/edit/", ClassroomUpdateView.as_view(), name="classroom_edit"),
    path("classrooms/<int:pk>/delete/", ClassroomSoftDeleteView.as_view(), name="classroom_delete"),
    path("classrooms/<int:pk>/restore/", ClassroomRestoreView.as_view(), name="classroom_restore"),
    path("gadgets/", GadgetListView.as_view(), name="gadget_list"),
    path("gadgets/add/", GadgetCreateView.as_view(), name="gadget_add"),
    path("gadgets/<int:pk>/", GadgetDetailView.as_view(), name="gadget_detail"),
    path("gadgets/<int:pk>/edit/", GadgetUpdateView.as_view(), name="gadget_edit"),
    path("gadgets/<int:pk>/delete/", GadgetSoftDeleteView.as_view(), name="gadget_delete"),
    path("gadgets/<int:pk>/restore/", GadgetRestoreView.as_view(), name="gadget_restore"),
    path("archived/", ArchivedResourcesView.as_view(), name="archived_list"),
    # Admin-only JSON CRUD API
    path("api/classrooms/", ClassroomApiListCreateView.as_view(), name="api_classroom_list"),
    path("api/classrooms/<int:pk>/", ClassroomApiDetailView.as_view(), name="api_classroom_detail"),
    path("api/classrooms/<int:pk>/restore/", ClassroomApiRestoreView.as_view(), name="api_classroom_restore"),
    path("api/materials/", MaterialApiListCreateView.as_view(), name="api_material_list"),
    path("api/materials/<int:pk>/", MaterialApiDetailView.as_view(), name="api_material_detail"),
    path("api/materials/<int:pk>/restore/", MaterialApiRestoreView.as_view(), name="api_material_restore"),
]
