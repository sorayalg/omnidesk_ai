"""Cache-based public onboarding limits; use a shared cache in deployment."""
from rest_framework.throttling import AnonRateThrottle


class SignupThrottle(AnonRateThrottle):
    scope = "organization_signup"
    rate = "10/min"


class LoginThrottle(AnonRateThrottle):
    scope = "account_login"
    rate = "10/min"


class ResendVerificationThrottle(AnonRateThrottle):
    scope = "email_verification_resend"
    rate = "10/min"


class VerifyEmailThrottle(AnonRateThrottle):
    scope = "email_verification"
    rate = "30/min"
