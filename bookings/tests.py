from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from resources.models import Classroom, Gadget

from .models import Booking


class BookingEngineAndOverlapPreventionTests(TestCase):
    def setUp(self):
        self.secret = "StrongAcademicPass!2026"
        self.prof_a = User.objects.create_user(
            username="prof_gauss",
            email="gauss@university.edu",
            password=self.secret,
            first_name="Carl",
            last_name="Gauss",
            role=User.Role.PROFESSOR,
            department="Mathematics",
        )
        self.prof_b = User.objects.create_user(
            username="prof_noether",
            email="noether@university.edu",
            password=self.secret,
            first_name="Emmy",
            last_name="Noether",
            role=User.Role.PROFESSOR,
            department="Algebra",
        )
        self.classroom = Classroom.objects.create(
            code="A-204",
            name="Linear Algebra Classroom",
            building="Main Academic Building",
            floor=2,
            capacity=40,
            room_type=Classroom.RoomType.LECTURE_ROOM,
        )
        self.gadget = Gadget.objects.create(
            inventory_code="PROJ-EPSON-99",
            name="Portable Lecture Projector",
            category=Gadget.Category.VIDEO_PROJECTOR,
            brand_model="Epson EB-2250U",
            storage_location="Building A IT Desk",
        )
        self.tomorrow = (timezone.localdate() + timedelta(days=1)).strftime("%Y-%m-%d")

    def test_classroom_booking_overlap_rejected_and_adjacent_allowed(self):
        self.client.force_login(self.prof_a)
        url = reverse("bookings:booking_create")

        r1 = self.client.post(
            url,
            {
                "resource_type": "CLASSROOM",
                "classroom": self.classroom.pk,
                "booking_date": self.tomorrow,
                "start_hour": "10:00",
                "end_hour": "12:00",
                "purpose": "MATH201 Linear Algebra Lecture",
            },
        )
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(Booking.objects.filter(status=Booking.Status.CONFIRMED).count(), 1)

        # Overlapping 11:00 -> 13:00 by another professor must be blocked
        self.client.force_login(self.prof_b)
        r_overlap = self.client.post(
            url,
            {
                "resource_type": "CLASSROOM",
                "classroom": self.classroom.pk,
                "booking_date": self.tomorrow,
                "start_hour": "11:00",
                "end_hour": "13:00",
                "purpose": "MATH305 Abstract Ring Theory",
            },
        )
        self.assertEqual(r_overlap.status_code, 200)
        self.assertContains(r_overlap, "Already booked from 10:00 to 12:00")
        self.assertEqual(Booking.objects.filter(status=Booking.Status.CONFIRMED).count(), 1)

        # Adjacent slot 12:00 -> 14:00 succeeds
        r_adj = self.client.post(
            url,
            {
                "resource_type": "CLASSROOM",
                "classroom": self.classroom.pk,
                "booking_date": self.tomorrow,
                "start_hour": "12:00",
                "end_hour": "14:00",
                "purpose": "MATH305 Abstract Ring Theory",
            },
        )
        self.assertEqual(r_adj.status_code, 302)
        self.assertEqual(Booking.objects.filter(status=Booking.Status.CONFIRMED).count(), 2)

    def test_gadget_double_booking_blocked_and_freed_on_cancel(self):
        url = reverse("bookings:booking_create")
        self.client.force_login(self.prof_a)
        self.client.post(
            url,
            {
                "resource_type": "GADGET",
                "gadget": self.gadget.pk,
                "booking_date": self.tomorrow,
                "start_hour": "14:00",
                "end_hour": "16:00",
                "purpose": "Graduate Physics Seminar Presentation",
            },
        )
        booking_a = Booking.objects.get(gadget=self.gadget)

        # Prof B cannot cancel Prof A's booking
        self.client.force_login(self.prof_b)
        self.assertEqual(
            self.client.post(reverse("bookings:booking_cancel", args=[booking_a.pk])).status_code,
            403,
        )

        # Prof B blocked on overlapping 14:30-15:30
        conflict = self.client.post(
            url,
            {
                "resource_type": "GADGET",
                "gadget": self.gadget.pk,
                "booking_date": self.tomorrow,
                "start_hour": "14:30",
                "end_hour": "15:30",
                "purpose": "Optics Colloquium Presentation",
            },
        )
        self.assertContains(conflict, "Already booked")

        # Prof A cancels -> Prof B can book!
        self.client.force_login(self.prof_a)
        self.client.post(reverse("bookings:booking_cancel", args=[booking_a.pk]))
        self.client.force_login(self.prof_b)
        ok = self.client.post(
            url,
            {
                "resource_type": "GADGET",
                "gadget": self.gadget.pk,
                "booking_date": self.tomorrow,
                "start_hour": "14:30",
                "end_hour": "15:30",
                "purpose": "Optics Colloquium Presentation",
            },
        )
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(
            Booking.objects.filter(gadget=self.gadget, status=Booking.Status.CONFIRMED).count(), 1
        )

    def test_all_mvt_templates_render_cleanly(self):
        admin_user = User.objects.create_user(
            username="admin_hilbert",
            email="hilbert@university.edu",
            password=self.secret,
            first_name="David",
            last_name="Hilbert",
            role=User.Role.ADMIN,
            department="University Administration",
        )
        self.client.force_login(admin_user)
        pages = [
            reverse("bookings:dashboard"),
            reverse("resources:classroom_list"),
            reverse("resources:classroom_detail", args=[self.classroom.pk]),
            reverse("resources:classroom_add"),
            reverse("resources:classroom_edit", args=[self.classroom.pk]),
            reverse("resources:classroom_delete", args=[self.classroom.pk]),
            reverse("resources:gadget_list"),
            reverse("resources:gadget_detail", args=[self.gadget.pk]),
            reverse("resources:gadget_add"),
            reverse("resources:gadget_edit", args=[self.gadget.pk]),
            reverse("resources:gadget_delete", args=[self.gadget.pk]),
            reverse("resources:archived_list"),
            reverse("bookings:booking_create"),
            reverse("bookings:my_bookings"),
            reverse("bookings:all_bookings"),
            reverse("accounts:user_list"),
            reverse("accounts:user_add"),
            reverse("accounts:user_edit", args=[self.prof_a.pk]),
        ]
        for page in pages:
            resp = self.client.get(page)
            self.assertEqual(resp.status_code, 200, f"Failed rendering {page}")


