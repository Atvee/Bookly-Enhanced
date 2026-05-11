"""Custom middleware for the Library Management System."""

import logging

from django.http import HttpRequest, HttpResponse

logger = logging.getLogger("library.middleware")


class SecurityHeadersMiddleware:
    """
    Middleware that adds security headers to all responses.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)

        # Add security headers
        response["X-Content-Type-Options"] = "nosniff"
        response["X-Frame-Options"] = "DENY"
        response["X-XSS-Protection"] = "1; mode=block"
        response["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response["Permissions-Policy"] = (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )

        # Add Content Security Policy for additional security
        # Note: CSP is configured to be permissive for development
        # In production, this should be more restrictive
        response["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )

        return response


class RequestLoggingMiddleware:
    """
    Middleware that logs all requests for debugging purposes.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # Log request details
        logger.debug(
            f"Request: {request.method} {request.path} "
            f"- User: {request.user if request.user.is_authenticated else 'Anonymous'}"
        )

        response = self.get_response(request)

        # Log response details
        logger.debug(f"Response: {response.status_code}")

        return response


class ActiveUserMiddleware:
    """
    Middleware that updates the last activity time for authenticated users.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.user.is_authenticated:
            # Update last activity in session
            from django.utils import timezone

            request.session["last_activity"] = timezone.now().isoformat()

        response = self.get_response(request)
        return response
