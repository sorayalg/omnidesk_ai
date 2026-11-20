from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_email_auth_and_account_types")]

    operations = [
        migrations.AddField(
            model_name="customuser", name="session_version",
            field=models.PositiveBigIntegerField(default=0, editable=False),
        ),
    ]
