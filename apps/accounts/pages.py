from django.core.exceptions import PermissionDenied
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .frontend import frontend_assets


def render_account_page(request, page):
    try:
        assets = frontend_assets()
    except (OSError, ValueError, KeyError):
        return secure_page_response(HttpResponse(
            "Frontend assets are unavailable. Please try again later.", status=503,
        ))
    titles = {
        "login": _("Sign in | OmniDesk"),
        "invitation": _("Accept invitation | OmniDesk"),
        "account": _("My account | OmniDesk"),
        "dashboard": _("Admin dashboard | OmniDesk"),
        "tickets": _("Tickets | OmniDesk"),
        "engineering": _("Engineering | OmniDesk"),
        "calendar": _("Calendar | OmniDesk"),
        "activity": _("Member activity | OmniDesk"),
    }
    config = {
        "page": page,
        "activityMemberId": request.resolver_match.kwargs.get("member_id") if request.resolver_match else None,
        "presenceInterval": settings.PRESENCE_INTERVAL * 1000,
        "logoUrl": static("accounts/images/omnidesk-logo.png"),
        "urls": {
            "csrf": reverse("accounts:csrf"),
            "tickets": reverse("tickets:list"),
            "calendar": reverse("calendar:list"),
            "ticketsPage": reverse("tickets-page"),
            "login": reverse("accounts:login"),
            "logout": reverse("accounts:logout"),
            "me": reverse("accounts:me"),
            "members": reverse("accounts:members"),
            "presence": reverse("accounts:presence"),
            "invitations": reverse("invitations:list-create"),
            "acceptInvitation": reverse("invitations:accept"),
            "workspace": reverse("workspace"),
            "dashboard": reverse("dashboard"),
            "loginPage": reverse("login"),
        },
    }
    response = render(request, "accounts/app.html", {
        "assets": assets, "app_config": config, "title": titles[page],
    })
    return secure_page_response(response)


def secure_page_response(response):
    response["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "style-src-attr 'unsafe-inline'; connect-src 'self'; img-src 'self'; font-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    response["Referrer-Policy"] = "no-referrer"
    return response


@never_cache
@require_GET
def login_page(request):
    if request.user.is_authenticated:
        return redirect("workspace")
    return render_account_page(request, "login")


@never_cache
@require_GET
def workspace_page(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if is_organization_admin(request.user):
        return redirect("dashboard")
    return render_account_page(request, "account")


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
    return render_account_page(request, "dashboard")


@never_cache
@require_GET
def tickets_page(request):
    if not request.user.is_authenticated:
        return redirect("login")
    from .permissions import HasActiveOrganization
    if not HasActiveOrganization().has_permission(request, None):
        raise PermissionDenied
    return render_account_page(request, "tickets")


@never_cache
@require_GET
def ticket_activity_page(request, member_id):
    if not request.user.is_authenticated:
        return redirect("login")
    from .permissions import HasActiveOrganization
    from apps.tickets.analytics import organization_members
    from django.shortcuts import get_object_or_404
    if not HasActiveOrganization().has_permission(request, None):
        raise PermissionDenied
    get_object_or_404(organization_members(request.user.organization_id), pk=member_id)
    return render_account_page(request, "activity")


@never_cache
@require_GET
def engineering_page(request):
    if not request.user.is_authenticated:
        return redirect("login")
    from .permissions import HasActiveOrganization
    if not HasActiveOrganization().has_permission(request, None):
        raise PermissionDenied
    return render_account_page(request, "engineering")


@never_cache
@require_GET
def calendar_page(request):
    if not request.user.is_authenticated:
        return redirect("login")
    from .permissions import HasActiveOrganization
    if not HasActiveOrganization().has_permission(request, None):
        raise PermissionDenied
    return render_account_page(request, "calendar")


@never_cache
@require_GET
def invitation_page(request):
    return render_account_page(request, "invitation")
