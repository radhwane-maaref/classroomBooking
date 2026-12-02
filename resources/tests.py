import json
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking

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
                    "building": "aaaa",
                    "floor": 1,
                    "room_type": "COMPUTER_LAB",
                    "capacity": 120,
                    "has_lab_workstations": False,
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

        # Valid Create -> 201
        create_resp = self.client.post(
            reverse("resources:api_classroom_list"),
            data=json.dumps(
                {
                    "code": "cs-lab-99",
                    "name": "Laboratoire Systèmes Distribués",
                    "building": "Bâtiment Informatique",
                    "floor": 3,
                    "room_type": "COMPUTER_LAB",
                    "capacity": 32,
                    "has_projector": True,
                    "has_smartboard": False,
                    "has_air_conditioning": True,
                    "has_lab_workstations": True,
                    "is_operational": True,
                    "description": "32 postes Linux dédiés aux travaux pratiques réseaux.",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 201)
        new_room = create_resp.json()["classroom"]
        self.assertEqual(new_room["code"], "CS-LAB-99")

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

