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
    paginate_by = 20

    def get_queryset(self):
        qs = Classroom.objects.prefetch_related("assigned_materials").all()
        q = self.request.GET.get("q", "").strip()
        room_type = self.request.GET.get("room_type", "").strip()
        min_capacity = self.request.GET.get("min_capacity", "").strip()
        status = self.request.GET.get("status", "").strip()
        operational = self.request.GET.get("operational", "").strip()

        if q:
            qs = qs.filter(
                Q(code__icontains=q)
                | Q(name__icontains=q)
                | Q(building__icontains=q)
                | Q(description__icontains=q)
            )
        if room_type in dict(Classroom.RoomType.choices):
            qs = qs.filter(room_type=room_type)
        if min_capacity:
            if min_capacity.isdigit() and int(min_capacity) > 0:
                qs = qs.filter(capacity__gte=int(min_capacity))
            else:
                self._filter_warning = "La capacité minimale doit être un entier positif."
        if status in dict(Classroom.Status.choices):
            qs = qs.filter(status=status)
        if operational == "1":
            qs = qs.filter(is_operational=True)
        elif operational == "0":
            qs = qs.filter(is_operational=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filter_form = AvailabilityFilterForm(self.request.GET or None)
        target_date, start_dt, end_dt, start_str, end_str = filter_form.get_resolved_window()
        conflicts = get_conflicting_bookings_map(
            start_dt=start_dt,
            end_dt=end_dt,
            resource_type=Booking.ResourceType.CLASSROOM,
        )

        enriched = []
        for room in ctx["classrooms"]:
            conflict = conflicts.get((Booking.ResourceType.CLASSROOM, room.id))
            materials_list = list(room.assigned_materials.all())
            enriched.append(
                {
                    "room": room,
                    "conflict": conflict,
                    "materials_count": len(materials_list),
                }
            )

        ctx.update(
            {
                "filter_form": filter_form,
                "selected_date": target_date,
                "selected_start": start_str,
                "selected_end": end_str,
                "room_type_choices": Classroom.RoomType.choices,
                "classroom_status_choices": Classroom.Status.choices,
                "selected_room_type": self.request.GET.get("room_type", ""),
                "selected_min_capacity": self.request.GET.get("min_capacity", ""),
                "selected_status": self.request.GET.get("status", ""),
                "selected_operational": self.request.GET.get("operational", ""),
                "filter_warning": getattr(self, "_filter_warning", ""),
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
        ctx["assigned_materials"] = self.object.assigned_materials.all().order_by("category", "name")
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
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            msg = "Conflit d'unicité : une salle active possède déjà ce code ou ce nom."
            form.add_error(None, msg)
            messages.error(self.request, msg)
            return self.form_invalid(form)
        room_label = f"{self.object.code} — {self.object.name}" if self.object.name else self.object.code
        messages.success(
            self.request,
            f"La salle « {room_label} » a été créée avec succès.",
        )
        return response


class ClassroomUpdateView(UniversityAdminRequiredMixin, UpdateView):
    model = Classroom
    form_class = ClassroomForm
    template_name = "resources/classroom_form.html"
    success_url = reverse_lazy("resources:classroom_list")

    def form_valid(self, form):
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            msg = "Conflit d'unicité : une autre salle active possède déjà ce code ou ce nom."
            form.add_error(None, msg)
            messages.error(self.request, msg)
            return self.form_invalid(form)
        room_label = f"{self.object.code} — {self.object.name}" if self.object.name else self.object.code
        messages.success(
            self.request,
            f"La salle « {room_label} » a été mise à jour avec succès.",
        )
        return response


class ClassroomSoftDeleteView(UniversityAdminRequiredMixin, DetailView):
    model = Classroom
    template_name = "resources/confirm_delete.html"
    context_object_name = "resource"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["resource_kind"] = "la salle"
        ctx["cancel_url"] = reverse_lazy("resources:classroom_list")
        ctx["upcoming_bookings"] = self.object.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        ).select_related("professor")
        ctx["assigned_materials"] = self.object.assigned_materials.all().order_by("inventory_code")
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
                b.cancel(user=request.user, reason="Salle archivée par l'administration universitaire")
                cancelled_count += 1
            detached_count = classroom.assigned_materials.count()
            classroom.delete(user=request.user)

        msg = f"La salle « {classroom.code} » a été archivée."
        if cancelled_count:
            msg += f" {cancelled_count} réservation(s) à venir ont été annulées automatiquement."
        if detached_count:
            msg += f" {detached_count} matériel(s) rattaché(s) ont été basculés en inventaire mobile."
        messages.warning(request, msg)
        return redirect("resources:classroom_list")


class ClassroomRestoreView(UniversityAdminRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk, *args, **kwargs):
        classroom = get_object_or_404(Classroom.all_objects.archived(), pk=pk)
        try:
            with transaction.atomic():
                classroom.restore()
            messages.success(request, f"La salle « {classroom.code} » a été restaurée dans le catalogue actif.")
        except IntegrityError:
            messages.error(
                request,
                f"Impossible de restaurer « {classroom.code} » : une autre salle active utilise déjà ce code ou ce nom.",
            )
        return redirect("resources:archived_list")


class GadgetListView(AuthenticatedUserRequiredMixin, ListView):
    model = Gadget
    template_name = "resources/gadget_list.html"
    context_object_name = "gadgets"
    paginate_by = 20

    def get_queryset(self):
        qs = Gadget.objects.select_related("assigned_classroom").all()
        q = self.request.GET.get("q", "").strip()
        category = self.request.GET.get("category", "").strip()
        status = self.request.GET.get("status", "").strip()
        condition = self.request.GET.get("condition", "").strip()
        classroom_param = self.request.GET.get("classroom", "").strip()

        if q:
            qs = qs.filter(
                Q(inventory_code__icontains=q)
                | Q(name__icontains=q)
                | Q(brand_model__icontains=q)
                | Q(storage_location__icontains=q)
                | Q(assigned_classroom__code__icontains=q)
                | Q(assigned_classroom__name__icontains=q)
            )
        if category in dict(Gadget.Category.choices):
            qs = qs.filter(category=category)
        if status in dict(Gadget.Status.choices):
            qs = qs.filter(status=status)
        if condition in dict(Gadget.ConditionStatus.choices):
            qs = qs.filter(condition_status=condition)
        if classroom_param == "unassigned":
            qs = qs.filter(assigned_classroom__isnull=True)
        elif classroom_param:
            if classroom_param.isdigit():
                qs = qs.filter(assigned_classroom_id=int(classroom_param))
            else:
                self._filter_warning = "Filtre de salle invalide ignoré."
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
                "material_status_choices": Gadget.Status.choices,
                "condition_choices": Gadget.ConditionStatus.choices,
                "classroom_choices": Classroom.objects.all().order_by("code"),
                "selected_category": self.request.GET.get("category", ""),
                "selected_status": self.request.GET.get("status", ""),
                "selected_condition": self.request.GET.get("condition", ""),
                "selected_classroom": self.request.GET.get("classroom", ""),
                "filter_warning": getattr(self, "_filter_warning", ""),
                "gadget_rows": enriched,
            }
        )
        return ctx


class GadgetDetailView(AuthenticatedUserRequiredMixin, DetailView):
    model = Gadget
    template_name = "resources/gadget_detail.html"
    context_object_name = "gadget"

    def get_queryset(self):
        return Gadget.objects.select_related("assigned_classroom").all()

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

    def get_initial(self):
        initial = super().get_initial()
        classroom_id = self.request.GET.get("classroom", "").strip()
        if classroom_id.isdigit():
            room = Classroom.objects.filter(pk=int(classroom_id)).first()
            if room is not None:
                initial["assigned_classroom"] = room.pk
        return initial

    def form_valid(self, form):
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            msg = "Conflit d'unicité : un équipement actif utilise déjà ce code d'inventaire."
            form.add_error("inventory_code", msg)
            messages.error(self.request, msg)
            return self.form_invalid(form)
        messages.success(
            self.request,
            f"L'équipement « {self.object.inventory_code} — {self.object.name} » a été créé avec succès.",
        )
        return response


class GadgetUpdateView(UniversityAdminRequiredMixin, UpdateView):
    model = Gadget
    form_class = GadgetForm
    template_name = "resources/gadget_form.html"
    success_url = reverse_lazy("resources:gadget_list")

    def form_valid(self, form):
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            msg = "Conflit d'unicité : un autre équipement actif utilise déjà ce code d'inventaire."
            form.add_error("inventory_code", msg)
            messages.error(self.request, msg)
            return self.form_invalid(form)
        messages.success(
            self.request,
            f"L'équipement « {self.object.inventory_code} — {self.object.name} » a été mis à jour avec succès.",
        )
        return response


class GadgetSoftDeleteView(UniversityAdminRequiredMixin, DetailView):
    model = Gadget
    template_name = "resources/confirm_delete.html"
    context_object_name = "resource"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["resource_kind"] = "l'équipement"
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
                b.cancel(user=request.user, reason="Équipement archivé par l'administration universitaire")
                cancelled_count += 1
            gadget.delete(user=request.user)

        msg = f"L'équipement « {gadget.inventory_code} » a été archivé."
        if cancelled_count:
            msg += f" {cancelled_count} réservation(s) à venir ont été annulées automatiquement."
        messages.warning(request, msg)
        return redirect("resources:gadget_list")


class GadgetRestoreView(UniversityAdminRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk, *args, **kwargs):
        gadget = get_object_or_404(Gadget.all_objects.archived(), pk=pk)
        try:
            with transaction.atomic():
                if gadget.assigned_classroom_id and Classroom.all_objects.filter(
                    pk=gadget.assigned_classroom_id, is_deleted=True
                ).exists():
                    gadget.assigned_classroom = None
                    gadget.save(update_fields=["assigned_classroom", "updated_at"])
                gadget.restore()
            messages.success(request, f"L'équipement « {gadget.inventory_code} » a été restauré dans le catalogue actif.")
        except IntegrityError:
            messages.error(
                request,
                f"Impossible de restaurer « {gadget.inventory_code} » : un autre équipement actif utilise déjà ce code d'inventaire.",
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
            .select_related("deleted_by", "assigned_classroom")
            .order_by("-deleted_at")
        )
        return ctx


class AdminResourceManageView(UniversityAdminRequiredMixin, TemplateView):
    """
    Console d'administration unifiée (CRUD Salles & Matériels) réservée à l'administration universitaire.
    """

    template_name = "resources/admin_manage.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            {
                "room_type_choices": Classroom.RoomType.choices,
                "classroom_status_choices": Classroom.Status.choices,
                "category_choices": Gadget.Category.choices,
                "material_status_choices": Gadget.Status.choices,
                "condition_choices": Gadget.ConditionStatus.choices,
                "active_classrooms": Classroom.objects.all().order_by("code"),
            }
        )
        return ctx
