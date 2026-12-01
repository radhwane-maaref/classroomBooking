from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountsSecurityAndRBACTests(TestCase):
    def setUp(self):
        cache.clear()
        self.test_secret = "StrongAcademicPass!2026"
        self.professor = User.objects.create_user(
            username="prof_curie",
            email="curie@university.edu",
            password=self.test_secret,
            first_name="Marie",
            last_name="Curie",
            role=User.Role.PROFESSOR,
            department="Physics Department",
        )
        self.admin_user = User.objects.create_user(
            username="uni_admin",
            email="admin@university.edu",
            password=self.test_secret,
            first_name=" Henri",
            last_name="Poincare",
            role=User.Role.ADMIN,
            department="University Administration",
        )

    def test_unauthenticated_visitors_redirected_to_login(self):
        protected_urls = [
            reverse("bookings:dashboard"),
            reverse("resources:classroom_list"),
            reverse("resources:gadget_list"),
            reverse("bookings:booking_create"),
            reverse("bookings:my_bookings"),
            reverse("accounts:user_list"),
        ]
        for url in protected_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse("accounts:login"), resp.url)

    def test_security_headers_applied_on_pages(self):
        resp = self.client.get(reverse("accounts:login"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Content-Security-Policy", resp.headers)
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")

        self.client.force_login(self.professor)
        dash = self.client.get(reverse("bookings:dashboard"))
        self.assertIn("no-store", dash.headers.get("Cache-Control", ""))

    def test_professor_forbidden_from_admin_user_management(self):
        self.client.force_login(self.professor)
        resp = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(resp.status_code, 403)

    def test_university_admin_can_access_user_management(self):
        self.client.force_login(self.admin_user)
        resp = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(resp.status_code, 200)

    def test_logout_requires_post_method(self):
        self.client.force_login(self.professor)
        get_resp = self.client.get(reverse("accounts:logout"))
        self.assertEqual(get_resp.status_code, 405)

        post_resp = self.client.post(reverse("accounts:logout"))
        self.assertEqual(post_resp.status_code, 302)

    def test_login_brute_force_lockout(self):
        login_url = reverse("accounts:login")
        for _ in range(5):
            resp = self.client.post(
                login_url, {"username": "prof_curie", "password": "wrong-password"}
            )
            self.assertEqual(resp.status_code, 200)

        locked_resp = self.client.post(
            login_url, {"username": "prof_curie", "password": self.test_secret}
        )
        self.assertEqual(locked_resp.status_code, 429)
        self.assertContains(locked_resp, "Too many failed sign-in attempts", status_code=429)

