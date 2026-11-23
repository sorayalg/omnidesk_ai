import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Trim
from django.db.models.lookups import Exact


def timezone_choices():
    """Resolve host timezone data without serializing it into every migration."""
    return [(name, name) for name in sorted(available_timezones())]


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
        choices=timezone_choices,
        validators=[validate_timezone],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Exact(Trim(models.F("name")), models.Value("")),
                name="organizations_name_not_empty",
            ),
        ]

    def clean(self):
        super().clean()
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Enter an organization name."})

    def __str__(self):
        return self.name
