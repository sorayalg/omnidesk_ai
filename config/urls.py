"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from apps.accounts import pages
from django.views.i18n import JavaScriptCatalog

urlpatterns = [
    path("jsi18n/", JavaScriptCatalog.as_view(packages=["apps.accounts"]), name="javascript-catalog"),
    path("", pages.workspace_page, name="workspace"),
    path("login/", pages.login_page, name="login"),
    path("join/", pages.invitation_page, name="invitation-page"),
    path("dashboard/", pages.dashboard_page, name="dashboard"),
    path("tickets/", pages.tickets_page, name="tickets-page"),
    path("engineering/", pages.engineering_page, name="engineering-page"),
    path("calendar/", pages.calendar_page, name="calendar-page"),
    path("tickets/analytics/<int:member_id>/", pages.ticket_activity_page, name="ticket-activity"),
    path("api/calendar/", include("apps.calendar.urls")),
    path("api/tickets/", include("apps.tickets.urls")),
    path("api/invitations/", include("apps.invitations.urls")),
    path("api/accounts/", include("apps.accounts.urls")),
    path('admin/', admin.site.urls),
]
