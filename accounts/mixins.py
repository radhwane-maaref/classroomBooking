from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied


class AuthenticatedUserRequiredMixin(AccessMixin):
    """
    Ensures the user is logged in and active before accessing classrooms, gadgets, or bookings.
    Unauthenticated visitors are redirected to the login page.
    """

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active:
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)


class UniversityAdminRequiredMixin(AccessMixin):
    """
    Restricts view access strictly to University Administration.
    - Unauthenticated visitors -> redirected to login page.
    - Authenticated non-admin professors -> 403 Forbidden.
    """

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active:
            return self.handle_no_permission()
        if not getattr(request.user, "is_university_admin", False):
            raise PermissionDenied("Seule l'administration universitaire peut effectuer cette action.")
        return super().dispatch(request, *args, **kwargs)
