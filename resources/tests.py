import json
import re
from datetime import timedelta
from html.parser import HTMLParser

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings.forms import BookingCreateForm
from bookings.models import Booking

from .forms import ClassroomForm, GadgetForm
from .models import Classroom, Gadget


class ResourcesValidationRBACAndSoftDeleteTests(TestCase):
    def setUp(self):
        self.secret = "StrongAcademicPass!2026"
        self.professor = User.objects.create_user(
            username="prof_turing",
            email="turing@university.edu",
            password=self.secret,
            first_name="Alan",
            last_name="Turing",
            role=User.Role.PROFESSOR,
            department="Computer Science",
        )
        self.admin_user = User.objects.create_user(
            username="admin_lovelace",
            email="lovelace@university.edu",
            password=self.secret,
            first_name="Ada",
            last_name="Lovelace",
            role=User.Role.ADMIN,
            department="University Administration",
        )
        self.classroom = Classroom.objects.create(
            code="B1-101",
            name="Discrete Mathematics Hall",
            building="Mathematics Building",
            floor=1,
            capacity=45,
            room_type=Classroom.RoomType.LECTURE_ROOM,
            has_projector=True,
        )
        self.gadget = Gadget.objects.create(
            inventory_code="PROJ-SONY-01",
            name="Laser Conference Projector",
            category=Gadget.Category.VIDEO_PROJECTOR,
            brand_model="Sony VPL-PHZ50",
            storage_location="IT Equipment Desk Room 002",
        )

    def test_professor_cannot_create_update_or_delete_resources(self):
        self.client.force_login(self.professor)
        admin_urls = [
            reverse("resources:classroom_add"),
            reverse("resources:classroom_edit", args=[self.classroom.pk]),
            reverse("resources:classroom_delete", args=[self.classroom.pk]),
            reverse("resources:gadget_add"),
            reverse("resources:gadget_edit", args=[self.gadget.pk]),
            reverse("resources:gadget_delete", args=[self.gadget.pk]),
            reverse("resources:archived_list"),
        ]
        for url in admin_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 403)

    def test_anti_nonsense_validation_blocks_invalid_classroom_and_gadget(self):
        bad_room = Classroom(
            code="12345",  # No building letter
            name="test",   # Forbidden placeholder
            building="aaaa",  # Repeated characters
            floor=1,
            capacity=8,  # Invalid for Amphitheater
            room_type=Classroom.RoomType.AMPHITHEATER,
        )
        with self.assertRaises(ValidationError) as ctx:
            bad_room.full_clean()
        self.assertIn("code", ctx.exception.message_dict)
        self.assertIn("name", ctx.exception.message_dict)
        self.assertIn("building", ctx.exception.message_dict)
        self.assertIn("capacity", ctx.exception.message_dict)

        bad_lab_gadget = Gadget(
            inventory_code="badcode",
            name="Digital Spectrometer",
            category=Gadget.Category.LAB_EQUIPMENT,
            brand_model=" Shimadzu UV-1900i",
            storage_location="Chemistry Vault Room 12",
            safety_and_usage_notes="",  # Mandatory for LAB_EQUIPMENT
        )
        with self.assertRaises(ValidationError) as g_ctx:
            bad_lab_gadget.full_clean()
        self.assertIn("inventory_code", g_ctx.exception.message_dict)
        self.assertIn("safety_and_usage_notes", g_ctx.exception.message_dict)

    def test_soft_deletion_preserves_database_row_and_supports_restore(self):
        self.client.force_login(self.admin_user)
        resp = self.client.post(reverse("resources:classroom_delete", args=[self.classroom.pk]))
        self.assertEqual(resp.status_code, 302)

        # Hidden from active manager
        self.assertEqual(Classroom.objects.filter(pk=self.classroom.pk).count(), 0)
        # Still preserved in SQLite via all_objects!
        archived = Classroom.all_objects.get(pk=self.classroom.pk)
        self.assertTrue(archived.is_deleted)
        self.assertIsNotNone(archived.deleted_at)
        self.assertEqual(archived.deleted_by, self.admin_user)

        # Archived list view renders both classrooms and gadgets cleanly
        arch_page = self.client.get(reverse("resources:archived_list"))
        self.assertEqual(arch_page.status_code, 200)
        self.assertContains(arch_page, "B1-101")

        # Restore works via POST
        restore_resp = self.client.post(reverse("resources:classroom_restore", args=[self.classroom.pk]))
        self.assertEqual(restore_resp.status_code, 302)
        self.assertEqual(Classroom.objects.filter(pk=self.classroom.pk).count(), 1)

        # Gadget soft-delete & restore also preserve DB row
        self.client.post(reverse("resources:gadget_delete", args=[self.gadget.pk]))
        self.assertEqual(Gadget.objects.filter(pk=self.gadget.pk).count(), 0)
        self.assertTrue(Gadget.all_objects.get(pk=self.gadget.pk).is_deleted)
        self.client.post(reverse("resources:gadget_restore", args=[self.gadget.pk]))
        self.assertEqual(Gadget.objects.filter(pk=self.gadget.pk).count(), 1)

    def test_classroom_material_relationship_and_detachment_on_archive(self):
        self.gadget.assigned_classroom = self.classroom
        self.gadget.save()

        self.client.force_login(self.admin_user)
        detail_resp = self.client.get(reverse("resources:classroom_detail", args=[self.classroom.pk]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, self.gadget.inventory_code)

        # Filtering gadget list by assigned classroom and unassigned
        filtered_resp = self.client.get(reverse("resources:gadget_list"), {"classroom": self.classroom.pk})
        self.assertContains(filtered_resp, self.gadget.inventory_code)
        unassigned_resp = self.client.get(reverse("resources:gadget_list"), {"classroom": "unassigned"})
        self.assertNotContains(unassigned_resp, self.gadget.inventory_code)

        # Delete confirmation page warns about attached materials
        confirm_resp = self.client.get(reverse("resources:classroom_delete", args=[self.classroom.pk]))
        self.assertContains(confirm_resp, self.gadget.inventory_code)

        # Archiving the classroom detaches assigned materials without deleting them
        self.client.post(reverse("resources:classroom_delete", args=[self.classroom.pk]))
        self.gadget.refresh_from_db()
        self.assertIsNone(self.gadget.assigned_classroom)
        self.assertFalse(self.gadget.is_deleted)

        # Cannot assign material to an archived classroom
        self.gadget.assigned_classroom = Classroom.all_objects.get(pk=self.classroom.pk)
        with self.assertRaises(ValidationError) as exc:
            self.gadget.full_clean()
        self.assertIn("assigned_classroom", exc.exception.message_dict)


class AdminCrudApiAndConsoleTests(TestCase):
    def setUp(self):
        self.secret = "StrongAcademicPass!2026"
        self.professor = User.objects.create_user(
            username="prof_euler",
            email="euler@university.edu",
            password=self.secret,
            first_name="Leonhard",
            last_name="Euler",
            role=User.Role.PROFESSOR,
            department="Mathematics",
        )
        self.admin_user = User.objects.create_user(
            username="admin_noether",
            email="admin_noether@university.edu",
            password=self.secret,
            first_name="Emmy",
            last_name="Noether",
            role=User.Role.ADMIN,
            department="University Administration",
        )
        self.classroom = Classroom.objects.create(
            code="C2-201",
            name="Analyse Numérique",
            building="Bâtiment Sciences C",
            floor=2,
            capacity=40,
            room_type=Classroom.RoomType.LECTURE_ROOM,
            has_projector=True,
        )
        self.material = Gadget.objects.create(
            inventory_code="LAB-OSC-10",
            name="Oscilloscope Numérique",
            category=Gadget.Category.LAB_EQUIPMENT,
            brand_model="Tektronix TBS1102C",
            storage_location="Armoire Physique C-201",
            assigned_classroom=self.classroom,
            safety_and_usage_notes="Vérifier la mise à la terre et la sonde x10 avant mesure.",
        )

    def test_api_and_console_require_university_admin(self):
        # Unauthenticated: console redirects, API returns 401 JSON
        self.assertEqual(self.client.get(reverse("resources:admin_manage")).status_code, 302)
        unauth_api = self.client.get(reverse("resources:api_classroom_list"))
        self.assertEqual(unauth_api.status_code, 401)
        self.assertEqual(unauth_api.json()["code"], "authentication_required")

        # Professor: console & API return 403
        self.client.force_login(self.professor)
        self.assertEqual(self.client.get(reverse("resources:admin_manage")).status_code, 403)
        prof_api = self.client.get(reverse("resources:api_classroom_list"))
        self.assertEqual(prof_api.status_code, 403)
        self.assertEqual(prof_api.json()["code"], "permission_denied")

        prof_post = self.client.post(
            reverse("resources:api_material_list"),
            data=json.dumps({"name": "Forbidden"}),
            content_type="application/json",
        )
        self.assertEqual(prof_post.status_code, 403)

    def test_classroom_api_crud_validation_search_and_delete_confirmation(self):
        self.client.force_login(self.admin_user)

        # Admin console renders cleanly
        console_resp = self.client.get(reverse("resources:admin_manage"))
        self.assertEqual(console_resp.status_code, 200)
        self.assertContains(console_resp, "admin_crud.js")

        # Malformed JSON -> 400
        bad_json = self.client.post(
            reverse("resources:api_classroom_list"),
            data="{invalid json",
            content_type="application/json",
        )
        self.assertEqual(bad_json.status_code, 400)
        self.assertEqual(bad_json.json()["code"], "invalid_json")

        # Unknown field -> 400
        unknown_resp = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps({"bogus_field": "abc"}),
            content_type="application/json",
        )
        self.assertEqual(unknown_resp.status_code, 400)
        self.assertEqual(unknown_resp.json()["code"], "unknown_fields")

        # Validation error (anti-nonsense + capacity rules) -> 400 with field_errors
        invalid_resp = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps(
                {
                    "code": "9999",
                    "name": "test",
                    "floor": 1,
                    "room_type": "COMPUTER_LAB",
                    "capacity": 120,
                    "has_lab_workstations": False,
                    "status": "OPERATIONAL",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(invalid_resp.status_code, 400)
        field_errors = invalid_resp.json()["field_errors"]
        self.assertIn("code", field_errors)
        self.assertIn("name", field_errors)
        self.assertIn("capacity", field_errors)
        self.assertIn("has_lab_workstations", field_errors)

        # Sending removed form field 'building' -> 400 unknown_fields
        removed_field_resp = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps(
                {
                    "code": "B1-900",
                    "building": "Bâtiment A",
                    "floor": 1,
                    "room_type": "LECTURE_ROOM",
                    "capacity": 30,
                    "status": "OPERATIONAL",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(removed_field_resp.status_code, 400)
        self.assertEqual(removed_field_resp.json()["code"], "unknown_fields")

        # Valid Create -> 201 (without building, with explicit status)
        create_resp = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps(
                {
                    "code": "cs-lab-99",
                    "name": "Laboratoire Systèmes Distribués",
                    "floor": 3,
                    "room_type": "COMPUTER_LAB",
                    "capacity": 32,
                    "has_projector": True,
                    "has_smartboard": False,
                    "has_air_conditioning": True,
                    "has_lab_workstations": True,
                    "status": "OPERATIONAL",
                    "description": "32 postes Linux dédiés aux travaux pratiques réseaux.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 201)
        new_room = create_resp.json()["classroom"]
        self.assertEqual(new_room["code"], "CS-LAB-99")
        self.assertEqual(new_room["building"], "")
        self.assertEqual(new_room["status"], "OPERATIONAL")
        self.assertTrue(new_room["is_operational"])
        self.assertTrue(new_room["is_bookable"])

        # Search & filter
        search_resp = self.client.get(
            reverse("resources:api_classroom_list"),
            {"q": "Distribués", "room_type": "COMPUTER_LAB", "min_capacity": "30"},
        )
        self.assertEqual(search_resp.status_code, 200)
        self.assertEqual(len(search_resp.json()["results"]), 1)

        # Invalid filter -> 400
        bad_filter = self.client.get(reverse("resources:api_classroom_list"), {"min_capacity": "abc"})
        self.assertEqual(bad_filter.status_code, 400)

        # PATCH partial update
        patch_resp = self.client.patch(
            reverse("resources:api_classroom_detail", args=[new_room["id"]]),
            data=json.dumps({"capacity": 40}),
            content_type="application/json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json()["classroom"]["capacity"], 40)

        # Create upcoming booking + attached material on self.classroom, then test delete confirmation
        tomorrow = timezone.now() + timedelta(days=1)
        start_dt = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0)
        end_dt = tomorrow.replace(hour=12, minute=0, second=0, microsecond=0)
        Booking.objects.create(
            professor=self.professor,
            resource_type=Booking.ResourceType.CLASSROOM,
            classroom=self.classroom,
            booking_date=start_dt.date(),
            start_time=start_dt,
            end_time=end_dt,
            purpose="Cours magistral d'analyse numérique",
        )

        # DELETE without confirmation -> 409 confirmation_required with impact counts
        preview_del = self.client.delete(
            reverse("resources:api_classroom_detail", args=[self.classroom.pk])
        )
        self.assertEqual(preview_del.status_code, 409)
        preview_data = preview_del.json()
        self.assertTrue(preview_data["confirmation_required"])
        self.assertEqual(preview_data["upcoming_bookings_count"], 1)
        self.assertEqual(preview_data["assigned_materials_count"], 1)

        # Confirmed DELETE -> 200, cancels booking and detaches material
        confirmed_del = self.client.delete(
            reverse("resources:api_classroom_detail", args=[self.classroom.pk]) + "?confirm=true"
        )
        self.assertEqual(confirmed_del.status_code, 200)
        del_data = confirmed_del.json()
        self.assertEqual(del_data["cancelled_bookings_count"], 1)
        self.assertEqual(del_data["detached_materials_count"], 1)
        self.material.refresh_from_db()
        self.assertIsNone(self.material.assigned_classroom)

        # Restore via API -> 200
        restore_resp = self.client.post(
            reverse("resources:api_classroom_restore", args=[self.classroom.pk])
        )
        self.assertEqual(restore_resp.status_code, 200)
        self.assertEqual(Classroom.objects.filter(pk=self.classroom.pk).count(), 1)

    def test_material_api_crud_relationship_and_error_handling(self):
        self.client.force_login(self.admin_user)

        # 404 on non-existent material
        self.assertEqual(
            self.client.get(reverse("resources:api_material_detail", args=[999999])).status_code,
            404,
        )

        # Create material linked to classroom -> 201
        create_resp = self.client.post(
            reverse("resources:api_material_list"),
            data=json.dumps(
                {
                    "inventory_code": "proj-sony-77",
                    "name": "Vidéoprojecteur Laser 4K",
                    "category": "VIDEO_PROJECTOR",
                    "brand_model": "Sony VPL-XW5000",
                    "storage_location": "Armoire Salle C2-201",
                    "condition_status": "EXCELLENT",
                    "assigned_classroom": self.classroom.pk,
                    "specifications": "2000 lumens laser, entrée HDMI 2.1",
                    "safety_and_usage_notes": "Laisser refroidir deux minutes après extinction.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 201)
        mat_data = create_resp.json()["material"]
        self.assertEqual(mat_data["inventory_code"], "PROJ-SONY-77")
        self.assertEqual(mat_data["assigned_classroom"]["code"], "C2-201")

        # Filter materials by classroom ID
        list_resp = self.client.get(
            reverse("resources:api_material_list"),
            {"classroom": self.classroom.pk},
        )
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(len(list_resp.json()["results"]), 2)

        # Update material to unassigned (mobile) and maintenance
        patch_resp = self.client.patch(
            reverse("resources:api_material_detail", args=[mat_data["id"]]),
            data=json.dumps({"assigned_classroom": None, "condition_status": "MAINTENANCE"}),
            content_type="application/json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertIsNone(patch_resp.json()["material"]["assigned_classroom"])
        self.assertFalse(patch_resp.json()["material"]["is_bookable"])

        # Delete preview & confirmed delete + restore
        preview = self.client.delete(
            reverse("resources:api_material_detail", args=[mat_data["id"]])
        )
        self.assertEqual(preview.status_code, 409)
        confirmed = self.client.delete(
            reverse("resources:api_material_detail", args=[mat_data["id"]]),
            data=json.dumps({"confirm": True}),
            content_type="application/json",
        )
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(Gadget.objects.filter(pk=mat_data["id"]).count(), 0)

        restored = self.client.post(
            reverse("resources:api_material_restore", args=[mat_data["id"]])
        )
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(Gadget.objects.filter(pk=mat_data["id"]).count(), 1)

    def test_classroom_optional_name_and_no_building_via_mvt_and_api(self):
        form = ClassroomForm()
        self.assertNotIn("building", form.fields)
        self.assertNotIn("is_operational", form.fields)
        self.assertIn("status", form.fields)
        self.assertFalse(form.fields["name"].required)
        self.assertEqual(form.fields["name"].label, "Nom de la salle (optionnel)")
        self.assertEqual(
            form.fields["name"].widget.attrs.get("placeholder"),
            "Optionnel — ex. Salle Ada Lovelace",
        )

        # Legacy create with is_operational=False sets status=MAINTENANCE
        legacy_room = Classroom.objects.create(
            code="LEG-01",
            floor=0,
            capacity=20,
            room_type=Classroom.RoomType.LECTURE_ROOM,
            is_operational=False,
        )
        self.assertEqual(legacy_room.status, Classroom.Status.MAINTENANCE)
        self.assertFalse(legacy_room.is_operational)
        self.assertFalse(legacy_room.is_bookable)
        self.assertEqual(str(legacy_room), "LEG-01")

        self.client.force_login(self.admin_user)

        # Create first unnamed classroom via MVT form without building
        mvt_create = self.client.post(
            reverse("resources:classroom_add"),
            {
                "code": "B2-201",
                "name": "",
                "floor": 2,
                "room_type": Classroom.RoomType.LECTURE_ROOM,
                "capacity": 35,
                "status": Classroom.Status.OPERATIONAL,
            },
        )
        self.assertEqual(mvt_create.status_code, 302)
        room_one = Classroom.objects.get(code="B2-201")
        self.assertEqual(room_one.name, "")
        self.assertEqual(room_one.building, "")
        self.assertEqual(str(room_one), "B2-201")

        # Create second unnamed classroom via API without name or building (no IntegrityError)
        api_create = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps(
                {
                    "code": "B2-202",
                    "floor": 2,
                    "room_type": Classroom.RoomType.SEMINAR_ROOM,
                    "capacity": 20,
                    "status": Classroom.Status.OPERATIONAL,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(api_create.status_code, 201)
        room_two_data = api_create.json()["classroom"]
        self.assertEqual(room_two_data["name"], "")
        self.assertEqual(room_two_data["building"], "")
        room_two = Classroom.objects.get(pk=room_two_data["id"])
        self.assertEqual(str(room_two), "B2-202")

        # Edit via MVT form to add a name, then clear it back to empty
        mvt_edit_named = self.client.post(
            reverse("resources:classroom_edit", args=[room_one.pk]),
            {
                "code": "B2-201",
                "name": "Salle Turing",
                "floor": 2,
                "room_type": Classroom.RoomType.LECTURE_ROOM,
                "capacity": 35,
                "status": Classroom.Status.OPERATIONAL,
            },
        )
        self.assertEqual(mvt_edit_named.status_code, 302)
        room_one.refresh_from_db()
        self.assertEqual(str(room_one), "B2-201 — Salle Turing")

        # Duplicate non-empty name with empty building is rejected cleanly
        dup_api = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps(
                {
                    "code": "B2-203",
                    "name": "salle turing",
                    "floor": 2,
                    "room_type": Classroom.RoomType.LECTURE_ROOM,
                    "capacity": 30,
                    "status": Classroom.Status.OPERATIONAL,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(dup_api.status_code, 400)
        self.assertIn("name", dup_api.json()["field_errors"])

        # Clearing name via PATCH API works cleanly
        patch_clear = self.client.patch(
            reverse("resources:api_classroom_detail", args=[room_one.pk]),
            data=json.dumps({"name": ""}),
            content_type="application/json",
        )
        self.assertEqual(patch_clear.status_code, 200)
        room_one.refresh_from_db()
        self.assertEqual(room_one.name, "")
        self.assertEqual(str(room_one), "B2-201")

    def test_classroom_and_gadget_status_updates_sync_and_booking_querysets(self):
        self.client.force_login(self.admin_user)

        # Admin manage console exposes both status choice sets
        manage_resp = self.client.get(reverse("resources:admin_manage"))
        self.assertEqual(manage_resp.status_code, 200)
        self.assertEqual(
            manage_resp.context["classroom_status_choices"], Classroom.Status.choices
        )
        self.assertEqual(
            manage_resp.context["material_status_choices"], Gadget.Status.choices
        )

        # Classroom PATCH -> MAINTENANCE syncs is_operational=False & removes from BookingCreateForm
        room_maint_resp = self.client.patch(
            reverse("resources:api_classroom_detail", args=[self.classroom.pk]),
            data=json.dumps({"status": Classroom.Status.MAINTENANCE}),
            content_type="application/json",
        )
        self.assertEqual(room_maint_resp.status_code, 200)
        room_json = room_maint_resp.json()["classroom"]
        self.assertEqual(room_json["status"], Classroom.Status.MAINTENANCE)
        self.assertEqual(room_json["status_display"], "En maintenance")
        self.assertFalse(room_json["is_operational"])
        self.assertFalse(room_json["is_bookable"])
        self.assertNotIn(self.classroom, BookingCreateForm().fields["classroom"].queryset)

        # Classroom MVT edit -> OUT_OF_SERVICE syncs is_operational=False & blocks Booking
        mvt_out = self.client.post(
            reverse("resources:classroom_edit", args=[self.classroom.pk]),
            {
                "code": self.classroom.code,
                "name": self.classroom.name,
                "floor": self.classroom.floor,
                "room_type": self.classroom.room_type,
                "capacity": self.classroom.capacity,
                "has_projector": self.classroom.has_projector,
                "status": Classroom.Status.OUT_OF_SERVICE,
            },
        )
        self.assertEqual(mvt_out.status_code, 302)
        self.classroom.refresh_from_db()
        self.assertEqual(self.classroom.status, Classroom.Status.OUT_OF_SERVICE)
        self.assertFalse(self.classroom.is_operational)
        self.assertFalse(self.classroom.is_bookable)
        self.assertNotIn(self.classroom, BookingCreateForm().fields["classroom"].queryset)

        tomorrow = timezone.now() + timedelta(days=1)
        start_dt = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0)
        end_dt = tomorrow.replace(hour=11, minute=0, second=0, microsecond=0)
        with self.assertRaises(ValidationError) as room_book_err:
            Booking(
                professor=self.professor,
                resource_type=Booking.ResourceType.CLASSROOM,
                classroom=self.classroom,
                booking_date=start_dt.date(),
                start_time=start_dt,
                end_time=end_dt,
                purpose="Séance test hors service",
            ).full_clean()
        self.assertIn("classroom", room_book_err.exception.message_dict)

        # Filter ClassroomListView & API by status=OUT_OF_SERVICE
        list_resp = self.client.get(
            reverse("resources:classroom_list"), {"status": Classroom.Status.OUT_OF_SERVICE}
        )
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list(list_resp.context["classrooms"]), [self.classroom])
        self.assertEqual(list_resp.context["selected_status"], Classroom.Status.OUT_OF_SERVICE)
        api_list_resp = self.client.get(
            reverse("resources:api_classroom_list"), {"status": Classroom.Status.OUT_OF_SERVICE}
        )
        self.assertEqual(api_list_resp.status_code, 200)
        self.assertEqual([r["id"] for r in api_list_resp.json()["results"]], [self.classroom.pk])

        # Classroom PATCH back to OPERATIONAL restores is_operational=True & bookability
        room_ok_resp = self.client.patch(
            reverse("resources:api_classroom_detail", args=[self.classroom.pk]),
            data=json.dumps({"status": Classroom.Status.OPERATIONAL}),
            content_type="application/json",
        )
        self.assertEqual(room_ok_resp.status_code, 200)
        self.classroom.refresh_from_db()
        self.assertTrue(self.classroom.is_operational)
        self.assertTrue(self.classroom.is_bookable)
        self.assertIn(self.classroom, BookingCreateForm().fields["classroom"].queryset)

        # GadgetForm has status select
        self.assertIn("status", GadgetForm().fields)
        self.assertIn(self.material, BookingCreateForm().fields["gadget"].queryset)

        # Material PATCH -> OUT_OF_SERVICE makes it non-bookable & excluded from BookingCreateForm
        mat_out_resp = self.client.patch(
            reverse("resources:api_material_detail", args=[self.material.pk]),
            data=json.dumps({"status": Gadget.Status.OUT_OF_SERVICE}),
            content_type="application/json",
        )
        self.assertEqual(mat_out_resp.status_code, 200)
        self.assertEqual(mat_out_resp.json()["material"]["status"], Gadget.Status.OUT_OF_SERVICE)
        self.assertEqual(mat_out_resp.json()["material"]["status_display"], "Hors service")
        self.assertFalse(mat_out_resp.json()["material"]["is_bookable"])
        self.material.refresh_from_db()
        self.assertNotIn(self.material, BookingCreateForm().fields["gadget"].queryset)
        with self.assertRaises(ValidationError) as mat_book_err:
            Booking(
                professor=self.professor,
                resource_type=Booking.ResourceType.GADGET,
                gadget=self.material,
                booking_date=start_dt.date(),
                start_time=start_dt,
                end_time=end_dt,
                purpose="TP test équipement hors service",
            ).full_clean()
        self.assertIn("gadget", mat_book_err.exception.message_dict)

        # Filter GadgetListView & API by status=OUT_OF_SERVICE
        gadget_list_resp = self.client.get(
            reverse("resources:gadget_list"), {"status": Gadget.Status.OUT_OF_SERVICE}
        )
        self.assertEqual(gadget_list_resp.status_code, 200)
        self.assertEqual(list(gadget_list_resp.context["gadgets"]), [self.material])
        self.assertEqual(gadget_list_resp.context["selected_status"], Gadget.Status.OUT_OF_SERVICE)
        api_mat_filter = self.client.get(
            reverse("resources:api_material_list"), {"status": Gadget.Status.OUT_OF_SERVICE}
        )
        self.assertEqual(api_mat_filter.status_code, 200)
        self.assertEqual([m["id"] for m in api_mat_filter.json()["results"]], [self.material.pk])

        # Material PATCH status back to AVAILABLE, then condition_status=MAINTENANCE syncs status=MAINTENANCE
        self.client.patch(
            reverse("resources:api_material_detail", args=[self.material.pk]),
            data=json.dumps({"status": Gadget.Status.AVAILABLE}),
            content_type="application/json",
        )
        mat_cond_maint = self.client.patch(
            reverse("resources:api_material_detail", args=[self.material.pk]),
            data=json.dumps({"condition_status": Gadget.ConditionStatus.MAINTENANCE}),
            content_type="application/json",
        )
        self.assertEqual(mat_cond_maint.status_code, 200)
        self.assertEqual(mat_cond_maint.json()["material"]["status"], Gadget.Status.MAINTENANCE)
        self.assertFalse(mat_cond_maint.json()["material"]["is_bookable"])

        # Material PATCH status back to AVAILABLE while condition_status==MAINTENANCE resets condition_status=GOOD
        mat_restore_avail = self.client.patch(
            reverse("resources:api_material_detail", args=[self.material.pk]),
            data=json.dumps({"status": Gadget.Status.AVAILABLE}),
            content_type="application/json",
        )
        self.assertEqual(mat_restore_avail.status_code, 200)
        mat_payload = mat_restore_avail.json()["material"]
        self.assertEqual(mat_payload["status"], Gadget.Status.AVAILABLE)
        self.assertEqual(mat_payload["condition_status"], Gadget.ConditionStatus.GOOD)
        self.assertTrue(mat_payload["is_bookable"])
        self.material.refresh_from_db()
        self.assertIn(self.material, BookingCreateForm().fields["gadget"].queryset)

        # Material MVT edit -> MAINTENANCE updates cleanly
        mvt_mat_maint = self.client.post(
            reverse("resources:gadget_edit", args=[self.material.pk]),
            {
                "inventory_code": self.material.inventory_code,
                "name": self.material.name,
                "category": self.material.category,
                "brand_model": self.material.brand_model,
                "storage_location": self.material.storage_location,
                "status": Gadget.Status.MAINTENANCE,
                "condition_status": self.material.condition_status,
                "assigned_classroom": self.classroom.pk,
                "safety_and_usage_notes": self.material.safety_and_usage_notes,
            },
        )
        self.assertEqual(mvt_mat_maint.status_code, 302)
        self.material.refresh_from_db()
        self.assertEqual(self.material.status, Gadget.Status.MAINTENANCE)
        self.assertFalse(self.material.is_bookable)
        self.assertNotIn(self.material, BookingCreateForm().fields["gadget"].queryset)


class _NavbarParser(HTMLParser):
    """Parse links, element IDs, and CSS classes inside <header class="navbar">."""

    def __init__(self):
        super().__init__()
        self.in_navbar = False
        self.header_depth = 0
        self.in_nav_links = False
        self.nav_depth = 0
        self.brand_href = None
        self.current_link_href = None
        self.current_link_parts = []
        self.nav_links = []
        self.ids = set()
        self.classes = set()

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        cls_tokens = set((attr_map.get("class") or "").split())
        if tag == "header" and not self.in_navbar and "navbar" in cls_tokens:
            self.in_navbar = True
            self.header_depth = 1
        elif self.in_navbar and tag == "header":
            self.header_depth += 1

        if not self.in_navbar:
            return

        if "id" in attr_map:
            self.ids.add(attr_map["id"])
        self.classes.update(cls_tokens)

        if tag == "a" and "brand" in cls_tokens and self.brand_href is None:
            self.brand_href = attr_map.get("href", "")

        if tag == "nav" and not self.in_nav_links and "nav-links" in cls_tokens:
            self.in_nav_links = True
            self.nav_depth = 1
        elif self.in_nav_links and tag == "nav":
            self.nav_depth += 1

        if self.in_nav_links and tag == "a":
            self.current_link_href = attr_map.get("href", "")
            self.current_link_parts = []

    def handle_data(self, data):
        if self.in_navbar and self.current_link_href is not None:
            self.current_link_parts.append(data)

    def handle_endtag(self, tag):
        if not self.in_navbar:
            return
        if self.in_nav_links and tag == "a" and self.current_link_href is not None:
            label = " ".join("".join(self.current_link_parts).split())
            self.nav_links.append((self.current_link_href, label))
            self.current_link_href = None
            self.current_link_parts = []
        if self.in_nav_links and tag == "nav":
            self.nav_depth -= 1
            if self.nav_depth == 0:
                self.in_nav_links = False
        if tag == "header":
            self.header_depth -= 1
            if self.header_depth == 0:
                self.in_navbar = False


class NavbarRoleVisibilityTests(TestCase):
    """Verify the minimalistic role-based navbar rendered by templates/base.html."""

    def setUp(self):
        self.secret = "StrongAcademicPass!2026"
        self.professor = User.objects.create_user(
            username="prof_curie",
            email="curie@university.edu",
            password=self.secret,
            first_name="Marie",
            last_name="Curie",
            role=User.Role.PROFESSOR,
            department="Physics",
        )
        self.admin_user = User.objects.create_user(
            username="admin_pascal",
            email="pascal@university.edu",
            password=self.secret,
            first_name="Blaise",
            last_name="Pascal",
            role=User.Role.ADMIN,
            department="University Administration",
        )

    def _get_navbar(self, url):
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        match = re.search(
            r'<header\b[^>]*class="[^"]*\bnavbar\b[^"]*"[^>]*>.*?</header>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match, f"Expected <header class='navbar'> on {url}")
        header_html = match.group(0)
        parser = _NavbarParser()
        parser.feed(header_html)
        parser.close()
        return header_html, parser

    def test_admin_navbar_renders_minimal_admin_links_only(self):
        self.client.force_login(self.admin_user)
        header_html, parser = self._get_navbar("/resources/manage/")

        self.assertEqual(parser.brand_href, reverse("resources:admin_manage"))
        self.assertEqual(
            parser.nav_links,
            [
                (reverse("resources:admin_manage"), "Gestion des ressources"),
                (reverse("bookings:all_bookings"), "Planning général"),
                (reverse("resources:archived_list"), "Archives"),
                (reverse("accounts:user_list"), "Utilisateurs"),
            ],
        )
        for expected in (
            "Gestion des ressources",
            "Planning général",
            "Archives",
            "Utilisateurs",
            "Déconnexion",
        ):
            self.assertIn(expected, header_html)

        for forbidden in (
            "Disponibilités",
            "Salles",
            "Équipements",
            "Réserver",
            "Mes réservations",
            "admin-subnav",
            "Administration universitaire",
        ):
            self.assertNotIn(forbidden, header_html)
        self.assertNotIn("admin-subnav", parser.ids)
        self.assertNotIn("role-pill", parser.classes)

    def test_professor_navbar_renders_professor_links_without_admin_links(self):
        self.client.force_login(self.professor)
        header_html, parser = self._get_navbar("/")

        self.assertEqual(parser.brand_href, reverse("bookings:dashboard"))
        self.assertEqual(
            parser.nav_links,
            [
                (reverse("bookings:dashboard"), "Disponibilités"),
                (reverse("resources:classroom_list"), "Salles"),
                (reverse("resources:gadget_list"), "Équipements"),
                (reverse("bookings:booking_create"), "Réserver"),
                (reverse("bookings:my_bookings"), "Mes réservations"),
            ],
        )
        for expected in (
            "Disponibilités",
            "Salles",
            "Équipements",
            "Réserver",
            "Mes réservations",
            "Déconnexion",
        ):
            self.assertIn(expected, header_html)

        nav_labels = [label for _, label in parser.nav_links]
        nav_hrefs = [href for href, _ in parser.nav_links]
        for admin_url, admin_label in (
            (reverse("resources:admin_manage"), "Gestion des ressources"),
            (reverse("bookings:all_bookings"), "Planning général"),
            (reverse("resources:archived_list"), "Archives"),
            (reverse("accounts:user_list"), "Utilisateurs"),
        ):
            self.assertNotIn(admin_label, nav_labels)
            self.assertNotIn(admin_url, nav_hrefs)
            self.assertNotIn(admin_url, header_html)
        self.assertIsNone(re.search(r">\s*Gestion des ressources\s*<", header_html))
        for forbidden_text in (
            "Planning général",
            "Archives",
            "Utilisateurs",
            "admin-subnav",
        ):
            self.assertNotIn(forbidden_text, header_html)


