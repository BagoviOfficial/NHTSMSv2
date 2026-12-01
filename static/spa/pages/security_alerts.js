import { React, MUI, apiFetch, extractList, formatDateTime } from '../api.js';
import { PageHeader } from '../components.js';

export function SecurityAlertsPage({ notify }) {
  const [rows, setRows] = React.useState([]);
  const [filter, setFilter] = React.useState('OPEN');
  const [selected, setSelected] = React.useState(null);
  const [note, setNote] = React.useState('');
  const [loading, setLoading] = React.useState(false);
  const [saving, setSaving] = React.useState(false);

  const load = React.useCallback(async () => {
    setLoading(true);
    try {
      const suffix = filter ? '?status=' + encodeURIComponent(filter) : '';
      setRows(extractList(await apiFetch('/api/v1/security-alerts/' + suffix)));
    } catch (err) { notify(err.message, 'error'); }
    finally { setLoading(false); }
  }, [filter, notify]);

  React.useEffect(() => { load(); }, [load]);

  const act = async (action) => {
    if (action === 'resolve' && !note.trim()) return;
    setSaving(true);
    try {
      await apiFetch('/api/v1/security-alerts/' + selected.id + '/' + action + '/', {
        method: 'POST', body: action === 'resolve' ? { note: note.trim() } : {},
      });
      notify('Alert response recorded in the audit trail.', 'success');
      setSelected(null); setNote(''); await load();
    } catch (err) { notify(err.message, 'error'); }
    finally { setSaving(false); }
  };

  const sev = (value) => value === 'CRITICAL' ? 'error' : value === 'HIGH' ? 'warning' : 'info';
  return React.createElement(MUI.Box, null,
    React.createElement(PageHeader, { title: 'Security Alert Centre', subtitle: 'Review detected events and record incident-response decisions.' }),
    React.createElement(MUI.Stack, { direction: 'row', spacing: 1, sx: { mb: 2 } },
      React.createElement(MUI.FormControl, { size: 'small', sx: { minWidth: 180 } },
        React.createElement(MUI.InputLabel, null, 'Status'),
        React.createElement(MUI.Select, { value: filter, label: 'Status', onChange: (e) => setFilter(e.target.value) },
          React.createElement(MUI.MenuItem, { value: 'OPEN' }, 'Open'),
          React.createElement(MUI.MenuItem, { value: 'ACKNOWLEDGED' }, 'Acknowledged'),
          React.createElement(MUI.MenuItem, { value: 'RESOLVED' }, 'Resolved'),
          React.createElement(MUI.MenuItem, { value: '' }, 'All'))),
      React.createElement(MUI.Button, { variant: 'outlined', onClick: load }, 'Refresh'),
      React.createElement(MUI.Typography, { color: 'text.secondary', sx: { alignSelf: 'center' } }, rows.length + ' alerts')),
    React.createElement(MUI.Paper, { variant: 'outlined' },
      React.createElement(MUI.TableContainer, null,
        React.createElement(MUI.Table, { size: 'small' },
          React.createElement(MUI.TableHead, null, React.createElement(MUI.TableRow, null,
            ...['Alert', 'Severity', 'Status', 'Events', 'Last detected', 'Review'].map((label) => React.createElement(MUI.TableCell, { key: label }, label)))),
          React.createElement(MUI.TableBody, null,
            loading ? React.createElement(MUI.TableRow, null, React.createElement(MUI.TableCell, { colSpan: 6, align: 'center' }, React.createElement(MUI.CircularProgress, { size: 24 }))) :
            rows.length ? rows.map((row) => React.createElement(MUI.TableRow, { key: row.id, hover: true },
              React.createElement(MUI.TableCell, null, React.createElement(MUI.Typography, { fontWeight: 700 }, row.title), React.createElement(MUI.Typography, { variant: 'caption', color: 'text.secondary' }, row.category)),
              React.createElement(MUI.TableCell, null, React.createElement(MUI.Chip, { size: 'small', color: sev(row.severity), label: row.severity })),
              React.createElement(MUI.TableCell, null, React.createElement(MUI.Chip, { size: 'small', variant: 'outlined', label: row.status })),
              React.createElement(MUI.TableCell, null, row.occurrence_count),
              React.createElement(MUI.TableCell, null, formatDateTime(row.last_seen)),
              React.createElement(MUI.TableCell, null, React.createElement(MUI.Button, { size: 'small', onClick: () => { setSelected(row); setNote(''); } }, 'Inspect')))) :
            React.createElement(MUI.TableRow, null, React.createElement(MUI.TableCell, { colSpan: 6, align: 'center' }, 'No alerts found.')))))),
    React.createElement(MUI.Dialog, { open: Boolean(selected), onClose: () => setSelected(null), fullWidth: true, maxWidth: 'md' },
      selected && React.createElement(React.Fragment, null,
        React.createElement(MUI.DialogTitle, null, selected.title),
        React.createElement(MUI.DialogContent, { dividers: true },
          React.createElement(MUI.Stack, { direction: 'row', spacing: 1, sx: { mb: 2 } },
            React.createElement(MUI.Chip, { color: sev(selected.severity), label: selected.severity }),
            React.createElement(MUI.Chip, { variant: 'outlined', label: selected.status })),
          React.createElement(MUI.Typography, { sx: { mb: 2 } }, selected.summary),
          React.createElement(MUI.Typography, { variant: 'caption', color: 'text.secondary' }, 'Actor / source key'),
          React.createElement(MUI.Typography, { sx: { overflowWrap: 'anywhere', mb: 1 } }, selected.actor_id_snapshot || 'Not attributed'),
          React.createElement(MUI.Typography, { variant: 'caption', color: 'text.secondary' }, 'First detected: ' + formatDateTime(selected.first_seen)),
          React.createElement(MUI.Typography, { variant: 'caption', display: 'block', color: 'text.secondary' }, 'Last detected: ' + formatDateTime(selected.last_seen)),
          React.createElement(MUI.Typography, { variant: 'subtitle2', sx: { mt: 2 } }, 'Source audit event identifiers'),
          React.createElement(MUI.Box, { component: 'pre', sx: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', bgcolor: 'action.hover', p: 1.5, borderRadius: 1, fontSize: 12 } }, JSON.stringify(selected.source_event_ids || [], null, 2)),
          selected.status !== 'RESOLVED' && React.createElement(MUI.TextField, { fullWidth: true, multiline: true, minRows: 2, label: 'Resolution note (required)', value: note, onChange: (e) => setNote(e.target.value), sx: { mt: 2 } })),
        React.createElement(MUI.DialogActions, null,
          React.createElement(MUI.Button, { onClick: () => setSelected(null) }, 'Close'),
          selected.status === 'OPEN' && React.createElement(MUI.Button, { variant: 'outlined', disabled: saving, onClick: () => act('acknowledge') }, 'Acknowledge'),
          selected.status !== 'RESOLVED' && React.createElement(MUI.Button, { variant: 'contained', color: 'success', disabled: saving || !note.trim(), onClick: () => act('resolve') }, 'Resolve')))));
}
