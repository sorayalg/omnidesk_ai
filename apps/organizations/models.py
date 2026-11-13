import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from django.core.exceptions import ValidationError
from django.db import models


TIMEZONE_CHOICES = [
    (timezone_name, timezone_name)
    for timezone_name in sorted(available_timezones())
]


def validate_timezone(value):
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError("Enter a valid IANA time zone.")


class Organization(models.Model):
    public_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=False)
    timezone = models.CharField(
        max_length=64,
        default="UTC",
        choices=TIMEZONE_CHOICES,
        validators=[validate_timezone],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name
