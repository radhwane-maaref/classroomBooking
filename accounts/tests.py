import html

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .forms import HardenedAuthenticationForm, ProfessorSignUpForm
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
        self.assertContains(locked_resp, "Trop de tentatives de connexion échouées", status_code=429)

    def test_professor_signup_page_renders_and_locks_professor_role(self):
        signup_url = reverse("accounts:signup")
        get_resp = self.client.get(signup_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "Inscription professeur")

        post_resp = self.client.post(
            signup_url,
            {
                "username": "prof_lagrange",
                "first_name": "Joseph",
                "last_name": "Lagrange",
                "email": "lagrange@universite.edu",
                "department": "Mathématiques appliquées",
                "password1": self.test_secret,
                "password2": self.test_secret,
                # Tentative d'élévation de privilège ignorée par le formulaire
                "role": User.Role.ADMIN,
                "is_superuser": "on",
            },
        )
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(post_resp.url, reverse("bookings:dashboard"))

        created = User.objects.get(username="prof_lagrange")
        self.assertEqual(created.role, User.Role.PROFESSOR)
        self.assertFalse(created.is_staff)
        self.assertFalse(created.is_superuser)
        self.assertTrue(created.is_active)

    def test_professor_signup_rejects_duplicate_email(self):
        resp = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "prof_dup",
                "first_name": "Pierre",
                "last_name": "Curie",
                "email": "curie@university.edu",
                "department": "Physique",
                "password1": self.test_secret,
                "password2": self.test_secret,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(
            resp.context["form"],
            "email",
            "Un compte utilise déjà cette adresse e-mail institutionnelle.",
        )

    def test_authenticated_user_redirected_from_signup(self):
        self.client.force_login(self.professor)
        resp = self.client.get(reverse("accounts:signup"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("bookings:dashboard"))

    def test_login_with_institutional_email_case_insensitive(self):
        resp = self.client.post(
            reverse("accounts:login"),
            {"username": "  CURIE@UNIVERSITY.EDU ", "password": self.test_secret},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("bookings:dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.professor.pk)

    def test_login_with_email_wrong_password_generic_error_and_lockout(self):
        login_url = reverse("accounts:login")
        bad_existing = self.client.post(
            login_url, {"username": "curie@university.edu", "password": "wrong-password"}
        )
        bad_unknown = self.client.post(
            login_url, {"username": "nobody@university.edu", "password": "wrong-password"}
        )
        self.assertEqual(bad_existing.status_code, 200)
        self.assertEqual(bad_unknown.status_code, 200)
        self.assertEqual(
            list(bad_existing.context["form"].non_field_errors()),
            list(bad_unknown.context["form"].non_field_errors()),
        )

        for _ in range(4):
            resp = self.client.post(
                login_url, {"username": "curie@university.edu", "password": "wrong-password"}
            )
            self.assertEqual(resp.status_code, 200)

        locked_resp = self.client.post(
            login_url, {"username": "CURIE@UNIVERSITY.EDU", "password": self.test_secret}
        )
        self.assertEqual(locked_resp.status_code, 429)
        self.assertContains(locked_resp, "Trop de tentatives de connexion échouées", status_code=429)

    def test_email_login_clears_rate_limit_counter(self):
        login_url = reverse("accounts:login")
        for _ in range(4):
            resp = self.client.post(
                login_url, {"username": "curie@university.edu", "password": "wrong-password"}
            )
            self.assertEqual(resp.status_code, 200)

        ok_resp = self.client.post(
            login_url, {"username": "CURIE@UNIVERSITY.EDU", "password": self.test_secret}
        )
        self.assertEqual(ok_resp.status_code, 302)
        self.assertEqual(ok_resp.url, reverse("bookings:dashboard"))

        self.client.post(reverse("accounts:logout"))

        # Counter was cleared on login, so 4 new failed attempts must not hit 429 yet
        for _ in range(4):
            resp = self.client.post(
                login_url, {"username": "curie@university.edu", "password": "wrong-password"}
            )
            self.assertEqual(resp.status_code, 200)

        second_ok = self.client.post(
            login_url, {"username": "curie@university.edu", "password": self.test_secret}
        )
        self.assertEqual(second_ok.status_code, 302)

    def test_inactive_user_cannot_login_by_email(self):
        User.objects.create_user(
            username="prof_inactive",
            email="inactive@university.edu",
            password=self.test_secret,
            first_name="Emile",
            last_name="Borel",
            role=User.Role.PROFESSOR,
            department="Mathématiques",
            is_active=False,
        )
        resp = self.client.post(
            reverse("accounts:login"),
            {"username": "inactive@university.edu", "password": self.test_secret},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_with_long_institutional_email(self):
        long_email = ("a" * 140) + "@university.edu"
        long_user = User.objects.create_user(
            username="prof_long",
            email=long_email,
            password=self.test_secret,
            first_name="Sofia",
            last_name="Kovalevskaia",
            role=User.Role.PROFESSOR,
            department="Mathématiques",
        )
        resp = self.client.post(
            reverse("accounts:login"),
            {"username": long_email, "password": self.test_secret},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), long_user.pk)

    def test_simplified_auth_forms_metadata_and_rendering(self):
        login_form = HardenedAuthenticationForm()
        self.assertEqual(login_form.fields["username"].label, "Nom d'utilisateur ou e-mail")
        self.assertEqual(login_form.fields["username"].max_length, 254)
        self.assertEqual(
            login_form.fields["username"].widget.attrs.get("placeholder"),
            "mcurie ou m.curie@universite.edu",
        )
        self.assertEqual(login_form.fields["username"].widget.attrs.get("autocomplete"), "username")
        self.assertTrue(login_form.fields["username"].widget.attrs.get("autofocus"))

        signup_form = ProfessorSignUpForm()
        self.assertTrue(signup_form.fields["first_name"].widget.attrs.get("autofocus"))
        self.assertNotIn("autofocus", signup_form.fields["username"].widget.attrs)
        self.assertEqual(
            signup_form.fields["username"].help_text,
            "Lettres, chiffres et . _ - @ + sans espace.",
        )
        self.assertEqual(
            signup_form.fields["password1"].help_text,
            "10 caractères minimum, sans vos nom ou e-mail.",
        )
        self.assertEqual(signup_form.fields["password2"].help_text, "")
        self.assertEqual(signup_form.fields["first_name"].widget.attrs.get("autocomplete"), "given-name")
        self.assertEqual(signup_form.fields["last_name"].widget.attrs.get("autocomplete"), "family-name")
        self.assertEqual(signup_form.fields["username"].widget.attrs.get("autocomplete"), "username")
        self.assertEqual(signup_form.fields["email"].widget.attrs.get("autocomplete"), "email")
        self.assertEqual(signup_form.fields["department"].widget.attrs.get("autocomplete"), "organization")
        self.assertEqual(signup_form.fields["password1"].widget.attrs.get("autocomplete"), "new-password")
        self.assertEqual(signup_form.fields["password2"].widget.attrs.get("autocomplete"), "new-password")

        login_resp = self.client.get(reverse("accounts:login"))
        self.assertEqual(login_resp.status_code, 200)
        login_html = html.unescape(login_resp.content.decode("utf-8"))
        self.assertIn("Nom d'utilisateur ou e-mail", login_html)
        self.assertIn('placeholder="mcurie ou m.curie@universite.edu"', login_html)
        self.assertIn('autocomplete="username"', login_html)

        signup_resp = self.client.get(reverse("accounts:signup"))
        self.assertEqual(signup_resp.status_code, 200)
        signup_html = html.unescape(signup_resp.content.decode("utf-8"))
        self.assertIn("Inscription professeur", signup_html)
        for placeholder in [
            "Marie",
            "Curie",
            "mcurie",
            "m.curie@universite.edu",
            "Physique",
            "10 caractères minimum",
            "Répétez le mot de passe",
        ]:
            self.assertIn(f'placeholder="{placeholder}"', signup_html)
        for token in ["given-name", "family-name", "username", "email", "organization", "new-password"]:
            self.assertIn(f'autocomplete="{token}"', signup_html)

    def test_non_superuser_admin_cannot_modify_or_deactivate_superuser(self):
        superuser = User.objects.create_superuser(
            username="root_admin",
            email="root_admin@university.edu",
            password=self.test_secret,
            first_name="Ada",
            last_name="Lovelace",
            department="Direction Générale",
        )
        edit_url = reverse("accounts:user_edit", args=[superuser.pk])

        # Non-superuser ADMIN cannot deactivate or modify a superuser
        self.client.force_login(self.admin_user)
        resp = self.client.post(
            edit_url,
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "root_admin@university.edu",
                "department": "Autre service",
                "role": User.Role.PROFESSOR,
                "is_active": "",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["form"].non_field_errors())
        superuser.refresh_from_db()
        self.assertTrue(superuser.is_active)
        self.assertEqual(superuser.role, User.Role.ADMIN)
        self.assertEqual(superuser.department, "Direction Générale")

        # Superuser can still update own profile (while staying active)
        self.client.force_login(superuser)
        ok_resp = self.client.post(
            edit_url,
            {
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "root_admin@university.edu",
                "department": "Présidence",
                "role": User.Role.ADMIN,
                "is_active": "on",
            },
        )
        self.assertEqual(ok_resp.status_code, 302)
        superuser.refresh_from_db()
        self.assertEqual(superuser.department, "Présidence")


