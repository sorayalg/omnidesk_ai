from django.shortcuts import redirect, render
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
    return render_account_page(request, "accounts/workspace.html")
