import django.db.models.deletion
from django.db import migrations, models
import django.utils.timezone
import uuid


class Migration(migrations.Migration):
    dependencies = [
        ('audit', '0005_security_incident_cases'),
    ]

    operations = [
        migrations.CreateModel(
            name='SecurityIncidentEscalation',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('level', models.PositiveSmallIntegerField()),
                ('threshold_minutes', models.PositiveIntegerField()),
                ('overdue_minutes', models.PositiveIntegerField()),
                ('triggered_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('notification_created_at', models.DateTimeField(blank=True, null=True)),
                ('notification_error', models.CharField(blank=True, default='', max_length=500)),
                ('case', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='escalations', to='audit.securityincidentcase')),
            ],
            options={'ordering': ['triggered_at', 'level']},
        ),
        migrations.AddConstraint(
            model_name='securityincidentescalation',
            constraint=models.UniqueConstraint(fields=('case', 'level'), name='audit_case_escalation_level_uniq'),
        ),
        migrations.AddIndex(
            model_name='securityincidentescalation',
            index=models.Index(fields=['notification_created_at', 'triggered_at'], name='audit_escal_notify_idx'),
        ),
    ]
