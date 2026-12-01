from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User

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

