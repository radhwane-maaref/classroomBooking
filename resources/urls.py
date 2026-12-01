from django.urls import path

from .views import (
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
]
