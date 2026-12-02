"""
Admin-only JSON CRUD API for University Classrooms and Materials (Gadgets).

All endpoints strictly require an active authenticated University Administration user
and return structured JSON responses for validation errors, conflicts, and permissions.
"""

import json

from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.forms.models import model_to_dict
from django.http import JsonResponse
from django.utils import timezone
from django.views import View

from bookings.models import Booking

from .forms import ClassroomForm, GadgetForm
from .models import Classroom, Gadget


def _json_error(message: str, code: str, status: int, extra: dict | None = None) -> JsonResponse:
    payload = {"error": message, "code": code}
    if extra:
        payload.update(extra)
    return JsonResponse(payload, status=status)


def _parse_json_body(request) -> dict:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Le corps de la requête doit être un objet JSON valide.") from exc
    if not isinstance(data, dict):
        raise ValueError("Le corps JSON doit être un objet clé/valeur.")
    return data


def _format_form_errors(form) -> dict[str, list[str]]:
    formatted: dict[str, list[str]] = {}
    for field, error_list in form.errors.get_json_data().items():
        formatted[field] = [entry["message"] for entry in error_list]
    return formatted


def _paginate_queryset(request, qs, default_size: int = 20, max_size: int = 100):
    raw_page = request.GET.get("page", "1").strip()
    raw_size = request.GET.get("page_size", str(default_size)).strip()
    if not raw_page.isdigit() or int(raw_page) < 1:
        return None, _json_error(
            "Le paramètre 'page' doit être un entier positif.",
            "invalid_pagination",
            400,
        )
    if not raw_size.isdigit() or not (1 <= int(raw_size) <= max_size):
        return None, _json_error(
            f"Le paramètre 'page_size' doit être compris entre 1 et {max_size}.",
            "invalid_pagination",
            400,
        )
    paginator = Paginator(qs, int(raw_size))
    page_num = min(int(raw_page), paginator.num_pages) if paginator.count else 1
    page_obj = paginator.get_page(page_num)
    meta = {
        "page": page_obj.number,
        "page_size": int(raw_size),
        "total_items": paginator.count,
        "total_pages": paginator.num_pages,
        "has_next": page_obj.has_next(),
        "has_previous": page_obj.has_previous(),
    }
    return (page_obj.object_list, meta), None


def serialize_classroom(room: Classroom, include_materials: bool = False) -> dict:
    materials = list(room.assigned_materials.all())
    data = {
        "id": room.pk,
        "code": room.code,
        "name": room.name,
        "building": room.building,
        "floor": room.floor,
        "capacity": room.capacity,
        "room_type": room.room_type,
        "room_type_display": room.get_room_type_display(),
        "has_projector": room.has_projector,
        "has_smartboard": room.has_smartboard,
        "has_air_conditioning": room.has_air_conditioning,
        "has_lab_workstations": room.has_lab_workstations,
        "status": room.status,
        "status_display": room.get_status_display(),
        "is_operational": room.is_operational,
        "is_bookable": room.is_bookable,
        "description": room.description,
        "assigned_materials_count": len(materials),
        "is_deleted": room.is_deleted,
        "deleted_at": room.deleted_at.isoformat() if room.deleted_at else None,
        "created_at": room.created_at.isoformat() if room.created_at else None,
        "updated_at": room.updated_at.isoformat() if room.updated_at else None,
    }
    if include_materials:
        data["assigned_materials"] = [
            {
                "id": m.pk,
                "inventory_code": m.inventory_code,
                "name": m.name,
                "category": m.category,
                "category_display": m.get_category_display(),
                "status": m.status,
                "status_display": m.get_status_display(),
                "condition_status": m.condition_status,
                "condition_status_display": m.get_condition_status_display(),
            }
            for m in materials
        ]
    return data


def serialize_material(gadget: Gadget) -> dict:
    room = gadget.assigned_classroom
    return {
        "id": gadget.pk,
        "inventory_code": gadget.inventory_code,
        "name": gadget.name,
        "category": gadget.category,
        "category_display": gadget.get_category_display(),
        "brand_model": gadget.brand_model,
        "storage_location": gadget.storage_location,
        "status": gadget.status,
        "status_display": gadget.get_status_display(),
        "condition_status": gadget.condition_status,
        "condition_status_display": gadget.get_condition_status_display(),
        "is_bookable": gadget.is_bookable,
        "assigned_classroom_id": gadget.assigned_classroom_id,
        "assigned_classroom": (
            {
                "id": room.pk,
                "code": room.code,
                "name": room.name,
                "building": room.building,
            }
            if room and not room.is_deleted
            else None
        ),
        "specifications": gadget.specifications,
        "safety_and_usage_notes": gadget.safety_and_usage_notes,
        "is_deleted": gadget.is_deleted,
        "deleted_at": gadget.deleted_at.isoformat() if gadget.deleted_at else None,
        "created_at": gadget.created_at.isoformat() if gadget.created_at else None,
        "updated_at": gadget.updated_at.isoformat() if gadget.updated_at else None,
    }


class AdminApiMixin:
    """
    Enforces strict University Administration access on JSON API endpoints.
    Returns 401 JSON for unauthenticated callers and 403 JSON for non-admin users.
    """

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active:
            return _json_error(
                "Authentification requise pour accéder à l'API d'administration.",
                "authentication_required",
                401,
            )
        if not getattr(request.user, "is_university_admin", False):
            return _json_error(
                "Accès refusé : privilèges d'administration universitaire requis.",
                "permission_denied",
                403,
            )
        return super().dispatch(request, *args, **kwargs)


class BaseAdminCrudMixin(AdminApiMixin):
    """
    Shared helpers for JSON payload validation, partial updates, and atomic saves.
    """

    model = None
    form_class = None

    def _build_form_data(self, payload: dict, instance=None, partial: bool = False) -> dict:
        allowed_fields = set(self.form_class.Meta.fields)
        if partial and instance is not None:
            data = model_to_dict(instance, fields=list(allowed_fields))
            for key, val in payload.items():
                if key in allowed_fields:
                    data[key] = val
        else:
            data = {key: val for key, val in payload.items() if key in allowed_fields}
            if instance is None and "status" in allowed_fields and "status" not in data:
                data["status"] = self.model._meta.get_field("status").default
        return data

    def _validate_and_save(self, payload: dict, instance=None, partial: bool = False):
        allowed_fields = set(self.form_class.Meta.fields)
        unknown_fields = sorted(set(payload.keys()) - allowed_fields)
        if unknown_fields:
            return None, _json_error(
                f"Champ(s) inconnu(s) : {', '.join(unknown_fields)}.",
                "unknown_fields",
                400,
                {"unknown_fields": unknown_fields},
            )

        form_data = self._build_form_data(payload, instance=instance, partial=partial)
        form = self.form_class(data=form_data, instance=instance)
        if not form.is_valid():
            return None, _json_error(
                "Les données soumises contiennent des erreurs de validation.",
                "validation_error",
                400,
                {"field_errors": _format_form_errors(form)},
            )

        try:
            with transaction.atomic():
                saved = form.save()
        except IntegrityError:
            return None, _json_error(
                "Conflit d'unicité en base de données : un enregistrement actif utilise déjà cet identifiant.",
                "integrity_conflict",
                409,
            )
        return saved, None

    def _is_delete_confirmed(self, request) -> tuple[bool, JsonResponse | None]:
        if request.GET.get("confirm", "").strip().lower() in {"1", "true", "yes"}:
            return True, None
        if request.body:
            try:
                body = _parse_json_body(request)
            except ValueError as exc:
                return False, _json_error(str(exc), "invalid_json", 400)
            if body.get("confirm") is True:
                return True, None
        return False, None


class ClassroomApiListCreateView(BaseAdminCrudMixin, View):
    model = Classroom
    form_class = ClassroomForm
    http_method_names = ["get", "post", "options"]

    def get(self, request):
        include_archived = request.GET.get("include_archived", "").strip().lower() in {"1", "true"}
        manager = Classroom.all_objects if include_archived else Classroom.objects
        qs = manager.prefetch_related("assigned_materials").all()

        q = request.GET.get("q", "").strip()
        room_type = request.GET.get("room_type", "").strip()
        building = request.GET.get("building", "").strip()
        status_filter = request.GET.get("status", "").strip()
        operational = request.GET.get("is_operational", "").strip().lower()
        min_capacity = request.GET.get("min_capacity", "").strip()

        if q:
            qs = qs.filter(
                Q(code__icontains=q)
                | Q(name__icontains=q)
                | Q(building__icontains=q)
                | Q(description__icontains=q)
            )
        if room_type:
            if room_type not in dict(Classroom.RoomType.choices):
                return _json_error("Type de salle invalide.", "invalid_filter", 400)
            qs = qs.filter(room_type=room_type)
        if building:
            qs = qs.filter(building__icontains=building)
        if status_filter:
            if status_filter not in dict(Classroom.Status.choices):
                return _json_error("Statut de salle invalide.", "invalid_filter", 400)
            qs = qs.filter(status=status_filter)
        if operational in {"true", "1"}:
            qs = qs.filter(is_operational=True)
        elif operational in {"false", "0"}:
            qs = qs.filter(is_operational=False)
        if min_capacity:
            if not min_capacity.isdigit() or int(min_capacity) < 1:
                return _json_error(
                    "Le filtre 'min_capacity' doit être un entier positif.",
                    "invalid_filter",
                    400,
                )
            qs = qs.filter(capacity__gte=int(min_capacity))

        paginated, err = _paginate_queryset(request, qs)
        if err:
            return err
        items, meta = paginated
        return JsonResponse(
            {
                "results": [serialize_classroom(room) for room in items],
                "pagination": meta,
            }
        )

    def post(self, request):
        try:
            payload = _parse_json_body(request)
        except ValueError as exc:
            return _json_error(str(exc), "invalid_json", 400)

        room, err = self._validate_and_save(payload)
        if err:
            return err
        return JsonResponse(
            {
                "message": f"Salle « {room.code} » créée avec succès.",
                "classroom": serialize_classroom(room, include_materials=True),
            },
            status=201,
        )


class ClassroomApiDetailView(BaseAdminCrudMixin, View):
    model = Classroom
    form_class = ClassroomForm
    http_method_names = ["get", "put", "patch", "delete", "options"]

    def _get_room(self, pk: int, include_archived: bool = False):
        manager = Classroom.all_objects if include_archived else Classroom.objects
        return manager.prefetch_related("assigned_materials").filter(pk=pk).first()

    def get(self, request, pk: int):
        room = self._get_room(pk, include_archived=True)
        if room is None:
            return _json_error("Salle introuvable.", "not_found", 404)
        upcoming_count = room.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        ).count()
        payload = serialize_classroom(room, include_materials=True)
        payload["upcoming_bookings_count"] = upcoming_count
        return JsonResponse({"classroom": payload})

    def put(self, request, pk: int):
        return self._update(request, pk, partial=False)

    def patch(self, request, pk: int):
        return self._update(request, pk, partial=True)

    def _update(self, request, pk: int, partial: bool):
        room = self._get_room(pk, include_archived=False)
        if room is None:
            return _json_error("Salle active introuvable.", "not_found", 404)
        try:
            payload = _parse_json_body(request)
        except ValueError as exc:
            return _json_error(str(exc), "invalid_json", 400)

        saved, err = self._validate_and_save(payload, instance=room, partial=partial)
        if err:
            return err
        return JsonResponse(
            {
                "message": f"Salle « {saved.code} » mise à jour avec succès.",
                "classroom": serialize_classroom(saved, include_materials=True),
            }
        )

    def delete(self, request, pk: int):
        room = self._get_room(pk, include_archived=False)
        if room is None:
            return _json_error("Salle active introuvable.", "not_found", 404)

        confirmed, err = self._is_delete_confirmed(request)
        if err:
            return err

        upcoming_qs = room.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        )
        upcoming_count = upcoming_qs.count()
        attached_count = room.assigned_materials.count()

        if not confirmed:
            room_label = f"{room.code} — {room.name}" if room.name else room.code
            return JsonResponse(
                {
                    "confirmation_required": True,
                    "code": "delete_confirmation_required",
                    "message": (
                        f"Confirmez l'archivage de la salle « {room_label} »."
                    ),
                    "classroom": serialize_classroom(room, include_materials=True),
                    "upcoming_bookings_count": upcoming_count,
                    "assigned_materials_count": attached_count,
                },
                status=409,
            )

        with transaction.atomic():
            cancelled_count = 0
            for booking in upcoming_qs:
                booking.cancel(user=request.user, reason="Salle archivée par l'administration universitaire")
                cancelled_count += 1
            room.delete(user=request.user)

        return JsonResponse(
            {
                "message": f"La salle « {room.code} » a été archivée.",
                "cancelled_bookings_count": cancelled_count,
                "detached_materials_count": attached_count,
                "classroom": serialize_classroom(room),
            }
        )


class ClassroomApiRestoreView(AdminApiMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk: int):
        room = Classroom.all_objects.archived().filter(pk=pk).first()
        if room is None:
            return _json_error("Salle archivée introuvable.", "not_found", 404)
        try:
            with transaction.atomic():
                room.restore()
        except IntegrityError:
            return _json_error(
                f"Impossible de restaurer « {room.code} » : une autre salle active utilise déjà ce code ou ce nom.",
                "integrity_conflict",
                409,
            )
        return JsonResponse(
            {
                "message": f"La salle « {room.code} » a été restaurée.",
                "classroom": serialize_classroom(room),
            }
        )


class MaterialApiListCreateView(BaseAdminCrudMixin, View):
    model = Gadget
    form_class = GadgetForm
    http_method_names = ["get", "post", "options"]

    @staticmethod
    def _normalize_material_payload(payload: dict) -> dict:
        normalized = dict(payload)
        if "assigned_classroom_id" in normalized and "assigned_classroom" not in normalized:
            normalized["assigned_classroom"] = normalized.pop("assigned_classroom_id")
        return normalized

    def get(self, request):
        include_archived = request.GET.get("include_archived", "").strip().lower() in {"1", "true"}
        manager = Gadget.all_objects if include_archived else Gadget.objects
        qs = manager.select_related("assigned_classroom").all()

        q = request.GET.get("q", "").strip()
        category = request.GET.get("category", "").strip()
        status_filter = request.GET.get("status", "").strip()
        condition = request.GET.get("condition_status", "").strip()
        classroom_param = request.GET.get("classroom", "").strip()

        if q:
            qs = qs.filter(
                Q(inventory_code__icontains=q)
                | Q(name__icontains=q)
                | Q(brand_model__icontains=q)
                | Q(storage_location__icontains=q)
                | Q(assigned_classroom__code__icontains=q)
                | Q(assigned_classroom__name__icontains=q)
            )
        if category:
            if category not in dict(Gadget.Category.choices):
                return _json_error("Catégorie de matériel invalide.", "invalid_filter", 400)
            qs = qs.filter(category=category)
        if status_filter:
            if status_filter not in dict(Gadget.Status.choices):
                return _json_error("Statut de matériel invalide.", "invalid_filter", 400)
            qs = qs.filter(status=status_filter)
        if condition:
            if condition not in dict(Gadget.ConditionStatus.choices):
                return _json_error("Statut d'état invalide.", "invalid_filter", 400)
            qs = qs.filter(condition_status=condition)
        if classroom_param == "unassigned":
            qs = qs.filter(assigned_classroom__isnull=True)
        elif classroom_param:
            if not classroom_param.isdigit():
                return _json_error(
                    "Le filtre 'classroom' doit être un identifiant numérique ou 'unassigned'.",
                    "invalid_filter",
                    400,
                )
            qs = qs.filter(assigned_classroom_id=int(classroom_param))

        paginated, err = _paginate_queryset(request, qs)
        if err:
            return err
        items, meta = paginated
        return JsonResponse(
            {
                "results": [serialize_material(item) for item in items],
                "pagination": meta,
            }
        )

    def post(self, request):
        try:
            payload = self._normalize_material_payload(_parse_json_body(request))
        except ValueError as exc:
            return _json_error(str(exc), "invalid_json", 400)

        gadget, err = self._validate_and_save(payload)
        if err:
            return err
        gadget = Gadget.objects.select_related("assigned_classroom").get(pk=gadget.pk)
        return JsonResponse(
            {
                "message": f"Matériel « {gadget.inventory_code} » créé avec succès.",
                "material": serialize_material(gadget),
            },
            status=201,
        )


class MaterialApiDetailView(BaseAdminCrudMixin, View):
    model = Gadget
    form_class = GadgetForm
    http_method_names = ["get", "put", "patch", "delete", "options"]

    def _get_material(self, pk: int, include_archived: bool = False):
        manager = Gadget.all_objects if include_archived else Gadget.objects
        return manager.select_related("assigned_classroom").filter(pk=pk).first()

    def get(self, request, pk: int):
        gadget = self._get_material(pk, include_archived=True)
        if gadget is None:
            return _json_error("Matériel introuvable.", "not_found", 404)
        upcoming_count = gadget.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        ).count()
        payload = serialize_material(gadget)
        payload["upcoming_bookings_count"] = upcoming_count
        return JsonResponse({"material": payload})

    def put(self, request, pk: int):
        return self._update(request, pk, partial=False)

    def patch(self, request, pk: int):
        return self._update(request, pk, partial=True)

    def _update(self, request, pk: int, partial: bool):
        gadget = self._get_material(pk, include_archived=False)
        if gadget is None:
            return _json_error("Matériel actif introuvable.", "not_found", 404)
        try:
            payload = MaterialApiListCreateView._normalize_material_payload(_parse_json_body(request))
        except ValueError as exc:
            return _json_error(str(exc), "invalid_json", 400)

        saved, err = self._validate_and_save(payload, instance=gadget, partial=partial)
        if err:
            return err
        saved = Gadget.objects.select_related("assigned_classroom").get(pk=saved.pk)
        return JsonResponse(
            {
                "message": f"Matériel « {saved.inventory_code} » mis à jour avec succès.",
                "material": serialize_material(saved),
            }
        )

    def delete(self, request, pk: int):
        gadget = self._get_material(pk, include_archived=False)
        if gadget is None:
            return _json_error("Matériel actif introuvable.", "not_found", 404)

        confirmed, err = self._is_delete_confirmed(request)
        if err:
            return err

        upcoming_qs = gadget.bookings.filter(
            status=Booking.Status.CONFIRMED,
            end_time__gte=timezone.now(),
        )
        upcoming_count = upcoming_qs.count()

        if not confirmed:
            return JsonResponse(
                {
                    "confirmation_required": True,
                    "code": "delete_confirmation_required",
                    "message": (
                        f"Confirmez l'archivage du matériel « {gadget.inventory_code} — {gadget.name} »."
                    ),
                    "material": serialize_material(gadget),
                    "upcoming_bookings_count": upcoming_count,
                },
                status=409,
            )

        with transaction.atomic():
            cancelled_count = 0
            for booking in upcoming_qs:
                booking.cancel(user=request.user, reason="Équipement archivé par l'administration universitaire")
                cancelled_count += 1
            gadget.delete(user=request.user)

        return JsonResponse(
            {
                "message": f"Le matériel « {gadget.inventory_code} » a été archivé.",
                "cancelled_bookings_count": cancelled_count,
                "material": serialize_material(gadget),
            }
        )


class MaterialApiRestoreView(AdminApiMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request, pk: int):
        gadget = Gadget.all_objects.archived().select_related("assigned_classroom").filter(pk=pk).first()
        if gadget is None:
            return _json_error("Matériel archivé introuvable.", "not_found", 404)
        try:
            with transaction.atomic():
                if gadget.assigned_classroom_id and Classroom.all_objects.filter(
                    pk=gadget.assigned_classroom_id, is_deleted=True
                ).exists():
                    gadget.assigned_classroom = None
                    gadget.save(update_fields=["assigned_classroom", "updated_at"])
                gadget.restore()
        except IntegrityError:
            return _json_error(
                f"Impossible de restaurer « {gadget.inventory_code} » : un autre équipement actif utilise déjà ce code d'inventaire.",
                "integrity_conflict",
                409,
            )
        return JsonResponse(
            {
                "message": f"Le matériel « {gadget.inventory_code} » a été restauré.",
                "material": serialize_material(gadget),
            }
        )
