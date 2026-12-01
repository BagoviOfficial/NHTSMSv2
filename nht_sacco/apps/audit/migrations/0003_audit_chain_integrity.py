import hashlib
import json

from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


def initialise_audit_chain_state(apps, schema_editor):
    ChainState = apps.get_model('audit', 'AuditChainState')
    ChainState.objects.get_or_create(pk=1, defaults={'last_hash': ''})


def backfill_audit_chain(apps, schema_editor):
    AuditLog = apps.get_model('audit', 'AuditLog')
    ChainState = apps.get_model('audit', 'AuditChainState')
    state = ChainState.objects.get(pk=1)
    previous_hash = ''
    rows = AuditLog.objects.order_by('timestamp', 'id').iterator()
    for row in rows:
        payload = {
            'id': str(row.pk),
            'actor_id': str(row.actor_id) if row.actor_id else None,
            'actor_username': row.actor_username,
            'action': row.action,
            'entity_type': row.entity_type,
            'entity_id': row.entity_id,
            'ip_address': row.ip_address,
            'user_agent': row.user_agent,
            'change_details': row.change_details or {},
            'outcome': row.outcome,
            'timestamp': row.timestamp.isoformat(),
            'previous_hash': previous_hash,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
        event_hash = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
        AuditLog.objects.filter(pk=row.pk).update(previous_hash=previous_hash, event_hash=event_hash)
        previous_hash = event_hash
        state.last_event_id = row.pk
    state.last_hash = previous_hash
    state.save(update_fields=['last_hash', 'last_event_id'])


def install_postgres_immutability_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute("""
        CREATE OR REPLACE FUNCTION nht_audit_log_reject_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log rows are append-only';
        END;
        $$ LANGUAGE plpgsql;
    """)
    schema_editor.execute("""
        CREATE TRIGGER nht_audit_log_append_only
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION nht_audit_log_reject_mutation();
    """)
    schema_editor.execute("""
        CREATE TRIGGER nht_audit_log_no_truncate
        BEFORE TRUNCATE ON audit_log
        FOR EACH STATEMENT EXECUTE FUNCTION nht_audit_log_reject_mutation();
    """)


def remove_postgres_immutability_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute("DROP TRIGGER IF EXISTS nht_audit_log_no_truncate ON audit_log;")
    schema_editor.execute("DROP TRIGGER IF EXISTS nht_audit_log_append_only ON audit_log;")
    schema_editor.execute("DROP FUNCTION IF EXISTS nht_audit_log_reject_mutation();")


class Migration(migrations.Migration):
    dependencies = [
        ('audit', '0002_alter_auditlog_action'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='auditlog',
            options={
                'ordering': ['-timestamp', '-id'],
                'verbose_name': 'Audit Log Entry',
                'verbose_name_plural': 'Audit Log Entries',
            },
        ),
        migrations.AlterField(
            model_name='auditlog',
            name='actor',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='audit_actions', to=settings.AUTH_USER_MODEL),
        ),
        migrations.CreateModel(
            name='AuditChainState',
            fields=[
                ('id', models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ('last_hash', models.CharField(blank=True, default='', max_length=64)),
                ('last_event_id', models.UUIDField(blank=True, null=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={'db_table': 'audit_chain_state'},
        ),
        migrations.AddField(
            model_name='auditlog',
            name='previous_hash',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='auditlog',
            name='event_hash',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.RunPython(initialise_audit_chain_state, migrations.RunPython.noop),
        migrations.RunPython(backfill_audit_chain, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='auditlog',
            constraint=models.CheckConstraint(
                condition=models.Q(event_hash__regex=r'^[0-9a-f]{64}$'),
                name='audit_event_hash_sha256',
            ),
        ),
        migrations.AddConstraint(
            model_name='auditlog',
            constraint=models.CheckConstraint(
                condition=models.Q(previous_hash='') | models.Q(previous_hash__regex=r'^[0-9a-f]{64}$'),
                name='audit_previous_hash_sha256',
            ),
        ),
        migrations.RunPython(install_postgres_immutability_trigger, remove_postgres_immutability_trigger),
    ]
