from django.shortcuts import redirect, render
from django.core.exceptions import PermissionDenied
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


def render_account_page(request, template):
    response = render(request, template)
    response["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self'; font-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    response["Referrer-Policy"] = "no-referrer"
    return response


@never_cache
@require_GET
def login_page(request):
    if request.user.is_authenticated:
        return redirect("workspace")
    return render_account_page(request, "accounts/login.html")


@never_cache
@require_GET
def workspace_page(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if is_organization_admin(request.user):
        return redirect("dashboard")
    return render_account_page(request, "accounts/workspace.html")


def is_organization_admin(user):
    return (
        user.is_authenticated and user.is_active
        and user.account_type == user.AccountType.ORGANIZATION
        and user.organization_id is not None and user.email_verified_at is not None
        and user.role == user.Role.ADMIN and not user.is_staff and not user.is_superuser
    )


@never_cache
@require_GET
def dashboard_page(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if not is_organization_admin(request.user):
        raise PermissionDenied
    return render_account_page(request, "accounts/dashboard.html")
