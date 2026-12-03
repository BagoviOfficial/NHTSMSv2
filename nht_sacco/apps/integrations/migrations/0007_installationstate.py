# First-run setup completion state.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def create_default_installation_state(apps, schema_editor):
    InstallationState = apps.get_model('integrations', 'InstallationState')
    InstallationState.objects.using(schema_editor.connection.alias).get_or_create(key='default')


class Migration(migrations.Migration):

    dependencies = [
        ('integrations', '0006_alter_companyprofile_public_base_url'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='InstallationState',
            fields=[
                ('key', models.CharField(default='default', editable=False, max_length=32, primary_key=True, serialize=False)),
                ('is_complete', models.BooleanField(db_index=True, default=False)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('completed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='completed_installations', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Installation State',
                'verbose_name_plural': 'Installation State',
                'db_table': 'integrations_installation_state',
            },
        ),
        migrations.RunPython(create_default_installation_state, migrations.RunPython.noop),
    ]
