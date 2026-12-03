from datetime import date

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import FormView, ListView, TemplateView

from accounts.mixins import AuthenticatedUserRequiredMixin, UniversityAdminRequiredMixin
from resources.models import Classroom, Gadget

from .forms import AvailabilityFilterForm, BookingCreateForm
from .models import Booking
from .services import create_booking_atomic, get_conflicting_bookings_map


class DashboardView(AuthenticatedUserRequiredMixin, TemplateView):
    template_name = "bookings/availability_dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filter_form = AvailabilityFilterForm(self.request.GET or None)
        target_date, start_dt, end_dt, start_str, end_str = filter_form.get_resolved_window()
        q = (self.request.GET.get("q") or "").strip()

        classrooms_qs = Classroom.objects.all()
        gadgets_qs = Gadget.objects.all()
        if q:
            classrooms_qs = classrooms_qs.filter(
                Q(code__icontains=q) | Q(name__icontains=q) | Q(building__icontains=q)
            )
            gadgets_qs = gadgets_qs.filter(
                Q(inventory_code__icontains=q)
                | Q(name__icontains=q)
                | Q(brand_model__icontains=q)
                | Q(storage_location__icontains=q)
            )

        conflicts = get_conflicting_bookings_map(start_dt=start_dt, end_dt=end_dt)

        classroom_items = []
        available_rooms_count = 0
        for room in classrooms_qs:
            conflict = conflicts.get((Booking.ResourceType.CLASSROOM, room.id))
            is_free = room.is_bookable and conflict is None
            if is_free:
                available_rooms_count += 1
            classroom_items.append({"room": room, "conflict": conflict, "is_free": is_free})

        gadget_items = []
        available_gadgets_count = 0
        for gadget in gadgets_qs:
            conflict = conflicts.get((Booking.ResourceType.GADGET, gadget.id))
            is_free = gadget.is_bookable and conflict is None
            if is_free:
                available_gadgets_count += 1
            gadget_items.append({"gadget": gadget, "conflict": conflict, "is_free": is_free})

        my_upcoming = (
            Booking.objects.filter(
                professor=self.request.user,
                status=Booking.Status.CONFIRMED,
                end_time__gte=timezone.now(),
            )
            .select_related("classroom", "gadget")
            .order_by("start_time")[:6]
        )

        ctx.update(
            {
                "filter_form": filter_form,
                "selected_date": target_date,
                "selected_start": start_str,
                "selected_end": end_str,
                "classroom_items": classroom_items,
                "gadget_items": gadget_items,
                "available_rooms_count": available_rooms_count,
                "total_rooms_count": len(classroom_items),
                "available_gadgets_count": available_gadgets_count,
                "total_gadgets_count": len(gadget_items),
                "my_upcoming_bookings": my_upcoming,
            }
        )
        return ctx


class BookingCreateView(AuthenticatedUserRequiredMixin, FormView):
    template_name = "bookings/booking_form.html"
    form_class = BookingCreateForm
    success_url = reverse_lazy("bookings:my_bookings")

    def get_initial(self):
        initial = super().get_initial()
        filter_helper = AvailabilityFilterForm(self.request.GET or None)
        target_date, _, _, start_str, end_str = filter_helper.get_resolved_window()
        initial["booking_date"] = target_date
        initial["start_hour"] = start_str
        initial["end_hour"] = end_str

        r_type = self.request.GET.get("type", "").strip().upper()
        classroom_id = self.request.GET.get("classroom", "").strip()
        gadget_id = self.request.GET.get("gadget", "").strip()

        if gadget_id.isdigit() or r_type == Booking.ResourceType.GADGET:
            initial["resource_type"] = Booking.ResourceType.GADGET
            if gadget_id.isdigit():
                initial["gadget"] = int(gadget_id)
        else:
            initial["resource_type"] = Booking.ResourceType.CLASSROOM
            if classroom_id.isdigit():
                initial["classroom"] = int(classroom_id)
        return initial

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["professor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        try:
            booking = create_booking_atomic(form.booking_instance)
        except ValidationError as exc:
            field_map = {
                "start_time": "start_hour",
                "end_time": "end_hour",
            }
            for field, msgs in getattr(exc, "message_dict", {None: exc.messages}).items():
                target_field = field_map.get(field, field)
                for msg in msgs:
                    form.add_error(target_field if target_field in form.fields else None, msg)
            return self.form_invalid(form)

        messages.success(
            self.request,
            f"Réservation confirmée pour « {booking.target_resource} » le {booking.booking_date:%d/%m/%Y}.",
        )
        return super().form_valid(form)


class MyBookingsListView(AuthenticatedUserRequiredMixin, ListView):
    model = Booking
    template_name = "bookings/my_bookings.html"
    context_object_name = "bookings"
    paginate_by = 20

    def get_queryset(self):
        return (
            Booking.objects.filter(professor=self.request.user)
            .select_related("classroom", "gadget")
            .order_by("-start_time")
        )


class BookingCancelView(AuthenticatedUserRequiredMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk, *args, **kwargs):
        booking = get_object_or_404(Booking, pk=pk)
        if booking.professor_id != request.user.id and not request.user.is_university_admin:
            raise PermissionDenied("Vous ne pouvez annuler que vos propres réservations.")

        if not booking.is_cancellable:
            messages.warning(request, "Cette réservation est déjà terminée ou annulée.")
        else:
            booking.cancel(user=request.user, reason="Annulée par l'utilisateur")
            messages.info(request, f"La réservation pour « {booking.target_resource} » a été annulée.")

        next_url = request.POST.get("next", "")
        if next_url == "manage" and request.user.is_university_admin:
            return redirect("bookings:all_bookings")
        return redirect("bookings:my_bookings")


class AllBookingsListView(UniversityAdminRequiredMixin, ListView):
    model = Booking
    template_name = "bookings/all_bookings.html"
    context_object_name = "bookings"
    paginate_by = 25

    def get_queryset(self):
        qs = Booking.objects.select_related("professor", "classroom", "gadget").order_by("-start_time")
        status = self.request.GET.get("status", "").strip()
        r_type = self.request.GET.get("resource_type", "").strip()
        date_str = self.request.GET.get("date", "").strip()

        if status in dict(Booking.Status.choices):
            qs = qs.filter(status=status)
        if r_type in dict(Booking.ResourceType.choices):
            qs = qs.filter(resource_type=r_type)
        if date_str:
            try:
                parsed_date = date.fromisoformat(date_str)
            except ValueError:
                parsed_date = None
            if parsed_date is not None:
                qs = qs.filter(booking_date=parsed_date)
        return qs
