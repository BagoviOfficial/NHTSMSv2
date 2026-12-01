from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounting", "0002_alter_journalentry_posted_by"),
    ]

    operations = [
        migrations.AlterField(
            model_name="journalentry",
            name="is_posted",
            field=models.BooleanField(default=False),
        ),
    ]
