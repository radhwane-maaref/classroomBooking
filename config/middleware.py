"""
Custom security headers middleware for strict defense-in-depth across all pages.
"""


class SecurityHeadersMiddleware:
    """
    Applies Content-Security-Policy, Permissions-Policy, and prevents browser caching
    of sensitive authenticated pages after logout.
    """

    CSP_POLICY = (
        "default-src 'self'; "
        "style-src 'self'; "
        "script-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'; "
        "base-uri 'self';"
    )

    PERMISSIONS_POLICY = (
        "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
        "magnetometer=(), microphone=(), payment=(), usb=()"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        response.setdefault("Content-Security-Policy", self.CSP_POLICY)
        response.setdefault("Permissions-Policy", self.PERMISSIONS_POLICY)

        if getattr(request, "user", None) and request.user.is_authenticated:
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"

        return response
