from django.urls import path

from . import views

app_name = "accounts"
urlpatterns = [
    path("csrf/", views.CsrfTokenView.as_view(), name="csrf"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("me/", views.CurrentAccountView.as_view(), name="me"),
    path("members/", views.OrganizationMemberListView.as_view(), name="members"),
    path("members/<int:member_id>/", views.OrganizationMemberUpdateView.as_view(), name="member-update"),
    path("presence/", views.PresenceHeartbeatView.as_view(), name="presence"),
    path("signup/", views.OrganizationSignupView.as_view(), name="signup"),
    path("verify-email/", views.EmailVerificationView.as_view(), name="verify-email"),
    path("verify-email/resend/", views.ResendVerificationView.as_view(), name="resend-verification"),
]
