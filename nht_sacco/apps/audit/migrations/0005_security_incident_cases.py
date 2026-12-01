import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone
import uuid


class Migration(migrations.Migration):
    dependencies = [
        ('audit', '0004_security_alerts'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SecurityIncidentCase',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('case_reference', models.CharField(blank=True, db_index=True, max_length=32, unique=True)),
                ('title', models.CharField(max_length=200)),
                ('summary', models.TextField()),
                ('severity', models.CharField(choices=[('MEDIUM', 'Medium'), ('HIGH', 'High'), ('CRITICAL', 'Critical')], default='HIGH', max_length=16)),
                ('priority', models.PositiveSmallIntegerField(choices=[(1, 'P1 - Critical'), (2, 'P2 - High'), (3, 'P3 - Medium'), (4, 'P4 - Low')], default=2)),
                ('status', models.CharField(choices=[('OPEN', 'Open'), ('TRIAGE', 'Triage'), ('INVESTIGATING', 'Investigating'), ('CONTAINED', 'Contained'), ('RESOLVED', 'Resolved'), ('CLOSED', 'Closed')], db_index=True, default='OPEN', max_length=20)),
                ('sla_due_at', models.DateTimeField(blank=True, null=True)),
                ('containment_notes', models.TextField(blank=True, default='')),
                ('root_cause', models.TextField(blank=True, default='')),
                ('resolution_summary', models.TextField(blank=True, default='')),
                ('opened_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('closed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('assigned_to', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='assigned_security_cases', to=settings.AUTH_USER_MODEL)),
                ('created_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='created_security_cases', to=settings.AUTH_USER_MODEL)),
                ('alerts', models.ManyToManyField(blank=True, related_name='incident_cases', to='audit.securityalert')),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.AddIndex(
            model_name='securityincidentcase',
            index=models.Index(fields=['status', 'priority', 'created_at'], name='audit_case_status_prio_idx'),
        ),
        migrations.CreateModel(
            name='SecurityIncidentCaseUpdate',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('notes', models.TextField()),
                ('update_type', models.CharField(default='NOTE', max_length=24)),
                ('previous_status', models.CharField(blank=True, default='', max_length=20)),
                ('new_status', models.CharField(blank=True, default='', max_length=20)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('author', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ('case', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='updates', to='audit.securityincidentcase')),
            ],
            options={'ordering': ['created_at']},
        ),
    ]
