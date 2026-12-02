import hashlib

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from .forms import (
    AdminUserCreateForm,
    AdminUserUpdateForm,
    HardenedAuthenticationForm,
    ProfessorSignUpForm,
)
from .mixins import UniversityAdminRequiredMixin
from .models import User


def _get_client_ip(request) -> str:
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _rate_limit_cache_key(request, username: str) -> str:
    ip = _get_client_ip(request)
    raw = f"{ip}:{(username or '').strip().lower()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"login_attempts:{digest}"


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = HardenedAuthenticationForm
    redirect_authenticated_user = True

    def _login_rate_limit_key(self, request=None) -> str:
        req = request or self.request
        return _rate_limit_cache_key(req, req.POST.get("username", ""))

    def post(self, request, *args, **kwargs):
        cache_key = self._login_rate_limit_key(request)
        attempts = cache.get(cache_key, 0)
        max_attempts = getattr(settings, "LOGIN_MAX_ATTEMPTS", 5)

        if attempts >= max_attempts:
            form = self.get_form()
            form.errors.clear()
            form.add_error(
                None,
                "Trop de tentatives de connexion échouées. Veuillez patienter 10 minutes avant de réessayer.",
            )
            return self.render_to_response(self.get_context_data(form=form), status=429)

        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        cache.delete(self._login_rate_limit_key())
        user = form.get_user()
        if user is not None:
            cache.delete(_rate_limit_cache_key(self.request, user.get_username()))
            messages.success(self.request, f"Bienvenue, {user.display_name}.")
        return super().form_valid(form)

    def form_invalid(self, form):
        cache_key = self._login_rate_limit_key()
        attempts = cache.get(cache_key, 0) + 1
        lockout_seconds = getattr(settings, "LOGIN_LOCKOUT_SECONDS", 600)
        cache.set(cache_key, attempts, timeout=lockout_seconds)
        return super().form_invalid(form)


class ProfessorSignUpView(CreateView):
    model = User
    form_class = ProfessorSignUpForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("bookings:dashboard")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("bookings:dashboard")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(
            self.request,
            f"Compte professeur créé avec succès. Bienvenue, {self.object.display_name}.",
        )
        return response


class CustomLogoutView(LogoutView):
    http_method_names = ["post", "options"]

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            messages.info(request, "Vous avez été déconnecté en toute sécurité.")
        return super().dispatch(request, *args, **kwargs)


class UserListView(UniversityAdminRequiredMixin, ListView):
    model = User
    template_name = "accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 20

    def get_queryset(self):
        qs = User.objects.all().order_by("role", "last_name", "username")
        role = self.request.GET.get("role", "").strip()
        q = self.request.GET.get("q", "").strip()
        if role in {User.Role.PROFESSOR, User.Role.ADMIN}:
            qs = qs.filter(role=role)
        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
                | Q(department__icontains=q)
            )
        return qs


class UserCreateView(UniversityAdminRequiredMixin, CreateView):
    model = User
    form_class = AdminUserCreateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Le compte « {self.object.username} » ({self.object.get_role_display()}) a été créé avec succès.",
        )
        return response


class UserUpdateView(UniversityAdminRequiredMixin, UpdateView):
    model = User
    form_class = AdminUserUpdateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["current_user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Le compte « {self.object.username} » a été mis à jour avec succès.",
        )
        return response
