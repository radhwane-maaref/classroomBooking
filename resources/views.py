from datetime import datetime

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from accounts.mixins import AuthenticatedUserRequiredMixin, UniversityAdminRequiredMixin
from bookings.forms import AvailabilityFilterForm
from bookings.models import Booking
from bookings.services import build_daily_timeline, get_conflicting_bookings_map

from .forms import ClassroomForm, GadgetForm
from .models import Classroom, Gadget


def _parse_query_date(raw_date: str):
    if raw_date:
        try:
            return datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            pass
    return timezone.localdate()


class ClassroomListView(AuthenticatedUserRequiredMixin, ListView):
    model = Classroom
    template_name = "resources/classroom_list.html"
    context_object_name = "classrooms"

    def get_queryset(self):
        qs = Classroom.objects.all()
        q = self.request.GET.get("q", "").strip()
        room_type = self.request.GET.get("room_type", "").strip()
        min_capacity = self.request.GET.get("min_capacity", "").strip()

        if q:
            qs = qs.filter(
                Q(code__icontains=q)
                | Q(name__icontains=q)
                | Q(building__icontains=q)
                | Q(description__icontains=q)
            )
        if room_type in dict(Classroom.RoomType.choices):
            qs = qs.filter(room_type=room_type)
        if min_capacity.isdigit():
            qs = qs.filter(capacity__gte=int(min_capacity))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filter_form = AvailabilityFilterForm(
            self.request.GET or None
        )
        target_date, start_dt, end_dt, start_str, end_str = filter_form.get_resolved_window()
        conflicts = get_conflicting_bookings_map(
            start_dt=start_dt,
            end_dt=end_dt,
            resource_type=Booking.ResourceType.CLASSROOM,
        )

        enriched = []
        for room in ctx["classrooms"]:
            conflict = conflicts.get((Booking.ResourceType.CLASSROOM, room.id))
            enriched.append({"room": room, "conflict": conflict})

        ctx.update(
            {
                "filter_form": filter_form,
                "selected_date": target_date,
                "selected_start": start_str,
                "selected_end": end_str,
                "room_type_choices": Classroom.RoomType.choices,
                "selected_room_type": self.request.GET.get("room_type", ""),
                "selected_min_capacity": self.request.GET.get("min_capacity", ""),
                "classroom_rows": enriched,
            }
        )
        return ctx


class ClassroomDetailView(AuthenticatedUserRequiredMixin, DetailView):
    model = Classroom
    template_name = "resources/classroom_detail.html"
    context_object_name = "classroom"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        target_date = _parse_query_date(self.request.GET.get("date", ""))
        ctx["selected_date"] = target_date
        ctx["timeline"] = build_daily_timeline(target_date=target_date, classroom=self.object)
        ctx["upcoming_bookings"] = (
            self.object.bookings.filter(
                status=Booking.Status.CONFIRMED,
                end_time__gte=timezone.now(),
            )
            .select_related("professor")
            .order_by("start_time")[:12]
        )
        return ctx


class ClassroomCreateView(UniversityAdminRequiredMixin, CreateView):
    model = Classroom
    form_class = ClassroomForm
    template_name = "resources/classroom_form.html"
    success_url = reverse_lazy("resources:classroom_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Classroom '{self.object.code} — {self.object.name}' created successfully.",
        )
        return response


class ClassroomUpdateView(UniversityAdminRequiredMixin, UpdateView):
    model = Classroom
    form_class = ClassroomForm
    template_name = "resources/classroom_form.html"
    success_url = reverse_lazy("resources:classroom_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Classroom '{self.object.code} — {self.object.name}' updated successfully.",
        )
        return response



class ClassroomSoftDeleteView(UniversityAdminRequiredMixin, DetailView):
    model = Classroom
    template_name = "resources/confirm_delete.html"
    context_object_name = "resource"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["resource_kind"] = "Classroom"
        ctx["cancel_url"] = reverse_lazy("resources:classroom_list")
        ctx["upcoming_bookings"] = self.object.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        ).select_related("professor")
        return ctx

    def post(self, request, *args, **kwargs):
        classroom = self.get_object()
        with transaction.atomic():
            upcoming = classroom.bookings.filter(
                status=Booking.Status.CONFIRMED,
                end_time__gte=timezone.now(),
            )
            cancelled_count = 0
            for b in upcoming:
                b.cancel(user=request.user, reason="Classroom archived by University Administration")
                cancelled_count += 1
            classroom.delete(user=request.user)

        msg = f"Classroom '{classroom.code}' was soft-deleted (archived)."
        if cancelled_count:
            msg += f" {cancelled_count} upcoming booking(s) were automatically cancelled."
        messages.warning(request, msg)
        return redirect("resources:classroom_list")


class ClassroomRestoreView(UniversityAdminRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk, *args, **kwargs):
        classroom = get_object_or_404(Classroom.all_objects.archived(), pk=pk)
        try:
            with transaction.atomic():
                classroom.restore()
            messages.success(request, f"Classroom '{classroom.code}' restored to active catalog.")
        except IntegrityError:
            messages.error(
                request,
                f"Cannot restore '{classroom.code}': another active classroom now uses that code or name.",
            )
        return redirect("resources:archived_list")


class GadgetListView(AuthenticatedUserRequiredMixin, ListView):
    model = Gadget
    template_name = "resources/gadget_list.html"
    context_object_name = "gadgets"

    def get_queryset(self):
        qs = Gadget.objects.all()
        q = self.request.GET.get("q", "").strip()
        category = self.request.GET.get("category", "").strip()

        if q:
            qs = qs.filter(
                Q(inventory_code__icontains=q)
                | Q(name__icontains=q)
                | Q(brand_model__icontains=q)
                | Q(storage_location__icontains=q)
            )
        if category in dict(Gadget.Category.choices):
            qs = qs.filter(category=category)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filter_form = AvailabilityFilterForm(self.request.GET or None)
        target_date, start_dt, end_dt, start_str, end_str = filter_form.get_resolved_window()
        conflicts = get_conflicting_bookings_map(
            start_dt=start_dt,
            end_dt=end_dt,
            resource_type=Booking.ResourceType.GADGET,
        )
        enriched = []
        for g in ctx["gadgets"]:
            conflict = conflicts.get((Booking.ResourceType.GADGET, g.id))
            enriched.append({"gadget": g, "conflict": conflict})

        ctx.update(
            {
                "filter_form": filter_form,
                "selected_date": target_date,
                "selected_start": start_str,
                "selected_end": end_str,
                "category_choices": Gadget.Category.choices,
                "selected_category": self.request.GET.get("category", ""),
                "gadget_rows": enriched,
            }
        )
        return ctx



class GadgetDetailView(AuthenticatedUserRequiredMixin, DetailView):
    model = Gadget
    template_name = "resources/gadget_detail.html"
    context_object_name = "gadget"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        target_date = _parse_query_date(self.request.GET.get("date", ""))
        ctx["selected_date"] = target_date
        ctx["timeline"] = build_daily_timeline(target_date=target_date, gadget=self.object)
        ctx["upcoming_bookings"] = (
            self.object.bookings.filter(
                status=Booking.Status.CONFIRMED,
                end_time__gte=timezone.now(),
            )
            .select_related("professor")
            .order_by("start_time")[:12]
        )
        return ctx


class GadgetCreateView(UniversityAdminRequiredMixin, CreateView):
    model = Gadget
    form_class = GadgetForm
    template_name = "resources/gadget_form.html"
    success_url = reverse_lazy("resources:gadget_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Gadget '{self.object.inventory_code} — {self.object.name}' created successfully.",
        )
        return response


class GadgetUpdateView(UniversityAdminRequiredMixin, UpdateView):
    model = Gadget
    form_class = GadgetForm
    template_name = "resources/gadget_form.html"
    success_url = reverse_lazy("resources:gadget_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Gadget '{self.object.inventory_code} — {self.object.name}' updated successfully.",
        )
        return response


class GadgetSoftDeleteView(UniversityAdminRequiredMixin, DetailView):
    model = Gadget
    template_name = "resources/confirm_delete.html"
    context_object_name = "resource"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["resource_kind"] = "University Gadget"
        ctx["cancel_url"] = reverse_lazy("resources:gadget_list")
        ctx["upcoming_bookings"] = self.object.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        ).select_related("professor")
        return ctx

    def post(self, request, *args, **kwargs):
        gadget = self.get_object()
        with transaction.atomic():
            upcoming = gadget.bookings.filter(
                status=Booking.Status.CONFIRMED,
                end_time__gte=timezone.now(),
            )
            cancelled_count = 0
            for b in upcoming:
                b.cancel(user=request.user, reason="Gadget archived by University Administration")
                cancelled_count += 1
            gadget.delete(user=request.user)

        msg = f"Gadget '{gadget.inventory_code}' was soft-deleted (archived)."
        if cancelled_count:
            msg += f" {cancelled_count} upcoming booking(s) were automatically cancelled."
        messages.warning(request, msg)
        return redirect("resources:gadget_list")


class GadgetRestoreView(UniversityAdminRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk, *args, **kwargs):
        gadget = get_object_or_404(Gadget.all_objects.archived(), pk=pk)
        try:
            with transaction.atomic():
                gadget.restore()
            messages.success(request, f"Gadget '{gadget.inventory_code}' restored to active catalog.")
        except IntegrityError:
            messages.error(
                request,
                f"Cannot restore '{gadget.inventory_code}': another active gadget uses that inventory tag.",
            )
        return redirect("resources:archived_list")


class ArchivedResourcesView(UniversityAdminRequiredMixin, TemplateView):
    template_name = "resources/archived_list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["archived_classrooms"] = (
            Classroom.all_objects.archived()
            .select_related("deleted_by")
            .order_by("-deleted_at")
        )
        ctx["archived_gadgets"] = (
            Gadget.all_objects.archived()
            .select_related("deleted_by")
            .order_by("-deleted_at")
        )
        return ctx

