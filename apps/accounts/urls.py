from django.urls import path

from . import views

app_name = "accounts"
urlpatterns = [
    path("signup/", views.OrganizationSignupView.as_view(), name="signup"),
    path("verify-email/", views.EmailVerificationView.as_view(), name="verify-email"),
    path("verify-email/resend/", views.ResendVerificationView.as_view(), name="resend-verification"),
]
