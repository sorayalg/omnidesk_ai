import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("organizations", "0002_organization_organizations_name_not_empty"),
    ]

    operations = [
        migrations.CreateModel(
            name="Subscription",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("active", "Active"), ("canceled", "Canceled")], default="active", max_length=20)),
                ("starts_at", models.DateTimeField()),
                ("ends_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("organization", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="subscription", to="organizations.organization")),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="subscriptions_positive_period"),
                    models.CheckConstraint(condition=models.Q(status__in=["active", "canceled"]), name="subscriptions_valid_status"),
                ],
            },
        ),
    ]
