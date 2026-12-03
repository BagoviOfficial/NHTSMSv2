import { React, MUI, apiFetch } from '../api.js';
import { MaterialIcon } from '../components.js';

const h = React.createElement;
const STEPS = ['SACCO profile', 'Integrations', 'Review & finish'];
const PROFILE_FIELDS = [
    ['legal_name', 'Registered legal name'],
    ['trading_name', 'SACCO / trading name'],
    ['short_name', 'Short name / acronym'],
    ['registration_number', 'SACCO registration number'],
    ['tax_pin', 'KRA PIN (optional)'],
    ['physical_address', 'Physical address'],
    ['postal_address', 'Postal address'],
    ['phone_numbers', 'Official telephone number(s)'],
    ['official_email', 'Official email address'],
    ['website', 'Website (optional)'],
    ['footer_text', 'Official document footer'],
];
const EMPTY_INTEGRATIONS = {
    daraja: { consumer_key: '', consumer_secret: '', business_shortcode: '', passkey: '', callback_token: '' },
    sms: { username: '', api_key: '', sender_id: '' },
    whatsapp: { api_token: '', phone_number_id: '', business_account_id: '', webhook_verify_token: '' },
    smtp: { host: '', port: '587', encryption: 'STARTTLS', username: '', password: '', sender_name: '', sender_email: '' },
};

function Field(props) {
    return h(MUI.TextField, {
        fullWidth: true, size: 'small', label: props.label, type: props.type || 'text',
        value: props.value == null ? '' : props.value, required: Boolean(props.required),
        multiline: Boolean(props.multiline), minRows: props.multiline ? 2 : undefined,
        autoComplete: 'off', onChange: (event) => props.onChange(event.target.value),
    });
}

function IntegrationCard(props) {
    return h(MUI.Card, { variant: 'outlined', sx: { height: '100%' } },
        h(MUI.CardContent, null,
            h(MUI.Typography, { variant: 'subtitle1', fontWeight: 800 }, props.title),
            h(MUI.Typography, { variant: 'body2', color: 'text.secondary', sx: { mb: 2 } }, props.description),
            h(MUI.Stack, { spacing: 1.5 }, props.children)
        )
    );
}

export function SetupWizardPage({ me, notify, onRefreshMe }) {
    const [step, setStep] = React.useState(0);
    const [profile, setProfile] = React.useState({});
    const [integrations, setIntegrations] = React.useState(EMPTY_INTEGRATIONS);
    const [enabled, setEnabled] = React.useState(false);
    const [completed, setCompleted] = React.useState(false);
    const [loading, setLoading] = React.useState(true);
    const [saving, setSaving] = React.useState(false);

    const load = React.useCallback(async () => {
        setLoading(true);
        try {
            const [state, company] = await Promise.all([
                apiFetch('/settings/api/v1/setup/status/'),
                apiFetch('/settings/api/v1/company-profile/'),
            ]);
            setEnabled(Boolean(state.enabled));
            setCompleted(Boolean(state.completed));
            setProfile(company || {});
        } catch (error) {
            notify(error.message, 'error');
        } finally {
            setLoading(false);
        }
    }, [notify]);

    React.useEffect(() => { load(); }, [load]);

    const updateProfile = (key, value) => setProfile((current) => ({ ...current, [key]: value }));
    const updateIntegration = (group, key, value) => setIntegrations((current) => ({
        ...current, [group]: { ...current[group], [key]: value },
    }));

    const saveProfile = async () => {
        const required = ['legal_name', 'trading_name', 'physical_address', 'phone_numbers', 'official_email'];
        if (required.some((key) => !String(profile[key] || '').trim())) {
            notify('Complete the legal name, trading name, physical address, telephone number and official email.', 'warning');
            return false;
        }
        setSaving(true);
        try {
            const payload = {};
            PROFILE_FIELDS.forEach(([key]) => { payload[key] = profile[key] || ''; });
            payload.primary_color = profile.primary_color || '#10315C';
            payload.secondary_color = profile.secondary_color || '#FF8A00';
            payload.change_notes = 'Initial SACCO profile setup';
            const saved = await apiFetch('/settings/api/v1/company-profile/', { method: 'PATCH', body: payload });
            setProfile(saved);
            notify('SACCO profile saved.', 'success');
            return true;
        } catch (error) {
            notify(error.message, 'error');
            return false;
        } finally {
            setSaving(false);
        }
    };

    const saveIntegrations = async () => {
        setSaving(true);
        try {
            await apiFetch('/settings/api/v1/setup/integrations/', { method: 'POST', body: integrations });
            notify('Integration settings saved. Missing providers can be configured later.', 'success');
            return true;
        } catch (error) {
            notify(error.message, 'error');
            return false;
        } finally {
            setSaving(false);
        }
    };

    const finish = async () => {
        setSaving(true);
        try {
            await apiFetch('/settings/api/v1/setup/complete/', { method: 'POST', body: {} });
            setCompleted(true);
            notify('Initial setup completed. The wizard is now locked.', 'success');
            window.location.hash = '';
            await onRefreshMe();
        } catch (error) {
            notify(error.message, 'error');
        } finally {
            setSaving(false);
        }
    };

    if (loading) return h(MUI.Box, { sx: { minHeight: '60vh', display: 'grid', placeItems: 'center' } }, h(MUI.CircularProgress));
    if (completed) return h(MUI.Alert, { severity: 'success', action: h(MUI.Button, { color: 'inherit', href: '/admin/' }, 'Open dashboard') }, 'Initial setup has already been completed. The wizard is locked.');
    if (!enabled) return h(MUI.Alert, { severity: 'info' }, 'The setup wizard is not enabled. Set NHT_SETUP_REQUIRED=True in the protected server environment and restart the application.');

    const profileInputs = PROFILE_FIELDS.map(([key, label]) => h(MUI.Grid, { key, size: { xs: 12, sm: 6 } },
        h(Field, {
            label, value: profile[key] || '',
            required: ['legal_name', 'trading_name', 'physical_address', 'phone_numbers', 'official_email'].includes(key),
            multiline: key === 'physical_address' || key === 'footer_text',
            type: key === 'official_email' ? 'email' : (key === 'website' ? 'url' : 'text'),
            onChange: (value) => updateProfile(key, value),
        })
    ));

    const darajaCard = h(IntegrationCard, { title: 'Safaricom Daraja (M-Pesa)', description: 'Sandbox credentials only at this stage.' },
        h(Field, { label: 'Consumer key', value: integrations.daraja.consumer_key, onChange: (v) => updateIntegration('daraja', 'consumer_key', v) }),
        h(Field, { label: 'Consumer secret', type: 'password', value: integrations.daraja.consumer_secret, onChange: (v) => updateIntegration('daraja', 'consumer_secret', v) }),
        h(Field, { label: 'Business shortcode', value: integrations.daraja.business_shortcode, onChange: (v) => updateIntegration('daraja', 'business_shortcode', v) }),
        h(Field, { label: 'Passkey', type: 'password', value: integrations.daraja.passkey, onChange: (v) => updateIntegration('daraja', 'passkey', v) }),
        h(Field, { label: 'Callback security token', type: 'password', value: integrations.daraja.callback_token, onChange: (v) => updateIntegration('daraja', 'callback_token', v) })
    );

    const smsCard = h(IntegrationCard, { title: 'SMS notifications', description: "Configure Africa's Talking when your account and sender ID are ready." },
        h(Field, { label: 'Provider username', value: integrations.sms.username, onChange: (v) => updateIntegration('sms', 'username', v) }),
        h(Field, { label: 'API key', type: 'password', value: integrations.sms.api_key, onChange: (v) => updateIntegration('sms', 'api_key', v) }),
        h(Field, { label: 'Sender ID', value: integrations.sms.sender_id, onChange: (v) => updateIntegration('sms', 'sender_id', v) })
    );

    const whatsappCard = h(IntegrationCard, { title: 'WhatsApp Cloud API', description: 'Meta Business credentials are optional and can be added later.' },
        h(Field, { label: 'System user access token', type: 'password', value: integrations.whatsapp.api_token, onChange: (v) => updateIntegration('whatsapp', 'api_token', v) }),
        h(Field, { label: 'Phone number ID', value: integrations.whatsapp.phone_number_id, onChange: (v) => updateIntegration('whatsapp', 'phone_number_id', v) }),
        h(Field, { label: 'WhatsApp Business Account ID', value: integrations.whatsapp.business_account_id, onChange: (v) => updateIntegration('whatsapp', 'business_account_id', v) }),
        h(Field, { label: 'Webhook verification token', type: 'password', value: integrations.whatsapp.webhook_verify_token, onChange: (v) => updateIntegration('whatsapp', 'webhook_verify_token', v) })
    );

    const smtpCard = h(IntegrationCard, { title: 'SMTP email', description: 'Optional outbound email configuration.' },
        h(Field, { label: 'SMTP host', value: integrations.smtp.host, onChange: (v) => updateIntegration('smtp', 'host', v) }),
        h(Field, { label: 'SMTP port', value: integrations.smtp.port, onChange: (v) => updateIntegration('smtp', 'port', v) }),
        h(MUI.TextField, { select: true, fullWidth: true, size: 'small', label: 'Encryption', value: integrations.smtp.encryption, onChange: (e) => updateIntegration('smtp', 'encryption', e.target.value) },
            h(MUI.MenuItem, { value: 'STARTTLS' }, 'STARTTLS'),
            h(MUI.MenuItem, { value: 'SSL' }, 'SSL/TLS'),
            h(MUI.MenuItem, { value: 'NONE' }, 'None')
        ),
        h(Field, { label: 'SMTP username', value: integrations.smtp.username, onChange: (v) => updateIntegration('smtp', 'username', v) }),
        h(Field, { label: 'SMTP password', type: 'password', value: integrations.smtp.password, onChange: (v) => updateIntegration('smtp', 'password', v) }),
        h(Field, { label: 'Sender name', value: integrations.smtp.sender_name, onChange: (v) => updateIntegration('smtp', 'sender_name', v) }),
        h(Field, { label: 'Sender email', value: integrations.smtp.sender_email, onChange: (v) => updateIntegration('smtp', 'sender_email', v) })
    );

    let panel;
    if (step === 0) {
        panel = h(MUI.Card, null, h(MUI.CardContent, null,
            h(MUI.Typography, { variant: 'h6', fontWeight: 800, sx: { mb: 0.5 } }, 'SACCO identity and contact details'),
            h(MUI.Typography, { variant: 'body2', color: 'text.secondary', sx: { mb: 2 } }, 'These details appear on reports, receipts, compliance cards and official documents.'),
            h(MUI.Grid, { container: true, spacing: 2 }, ...profileInputs,
                h(MUI.Grid, { size: { xs: 12, sm: 6 } }, h(Field, { label: 'Primary brand colour (hex)', value: profile.primary_color || '#10315C', onChange: (v) => updateProfile('primary_color', v) })),
                h(MUI.Grid, { size: { xs: 12, sm: 6 } }, h(Field, { label: 'Accent colour (hex)', value: profile.secondary_color || '#FF8A00', onChange: (v) => updateProfile('secondary_color', v) }))
            )
        ));
    } else if (step === 1) {
        panel = h(MUI.Stack, { spacing: 2 },
            h(MUI.Alert, { severity: 'warning' }, 'Integrations are optional. Leave credentials blank to configure them later in System Settings. Do not enter live M-Pesa credentials here; live activation requires a separate authorised change.'),
            h(MUI.Grid, { container: true, spacing: 2 },
                h(MUI.Grid, { size: { xs: 12, md: 6 } }, darajaCard),
                h(MUI.Grid, { size: { xs: 12, md: 6 } }, smsCard),
                h(MUI.Grid, { size: { xs: 12, md: 6 } }, whatsappCard),
                h(MUI.Grid, { size: { xs: 12, md: 6 } }, smtpCard)
            )
        );
    } else {
        panel = h(MUI.Stack, { spacing: 2 },
            h(MUI.Card, null, h(MUI.CardContent, null,
                h(MUI.Typography, { variant: 'h6', fontWeight: 800 }, 'Review installation details'),
                h(MUI.List, { dense: true },
                    h(MUI.ListItem, null, h(MUI.ListItemText, { primary: 'SACCO', secondary: profile.trading_name || 'Not supplied' })),
                    h(MUI.ListItem, null, h(MUI.ListItemText, { primary: 'Registered name', secondary: profile.legal_name || 'Not supplied' })),
                    h(MUI.ListItem, null, h(MUI.ListItemText, { primary: 'Official email', secondary: profile.official_email || 'Not supplied' })),
                    h(MUI.ListItem, null, h(MUI.ListItemText, { primary: 'M-Pesa', secondary: 'Sandbox only; live payments remain disabled' })),
                    h(MUI.ListItem, null, h(MUI.ListItemText, { primary: 'Optional integrations', secondary: 'Missing provider credentials can be added later in System Settings.' }))
                )
            )),
            h(MUI.Alert, { severity: 'success', icon: h(MaterialIcon, { name: 'verified_user' }) }, 'Finishing setup permanently locks this first-run wizard. SACCO details and integrations remain editable later in System Settings.')
        );
    }

    return h(MUI.Box, { sx: { maxWidth: 1120, mx: 'auto', p: { xs: 1, sm: 2 } } },
        h(MUI.Stack, { direction: 'row', spacing: 1.5, alignItems: 'center', sx: { mb: 1 } },
            h(MUI.Avatar, { sx: { bgcolor: 'primary.main', width: 48, height: 48 } }, h(MaterialIcon, { name: 'settings_suggest' })),
            h(MUI.Box, null,
                h(MUI.Typography, { variant: 'h4', fontWeight: 800 }, 'Welcome to NHT-SMS'),
                h(MUI.Typography, { color: 'text.secondary' }, 'Complete the initial SACCO configuration before opening the operations dashboard.')
            )
        ),
        h(MUI.Alert, { severity: 'info', icon: h(MaterialIcon, { name: 'shield' }), sx: { my: 2 } },
            'Signed in as ' + (me?.user?.full_name || me?.user?.username || 'Super Administrator') + '. Provider credentials are encrypted at rest and never returned to this page. M-Pesa remains in sandbox during onboarding.'
        ),
        h(MUI.Paper, { variant: 'outlined', sx: { p: { xs: 1.5, sm: 3 }, mb: 2 } },
            h(MUI.Stepper, { activeStep: step, alternativeLabel: true }, ...STEPS.map((label) => h(MUI.Step, { key: label }, h(MUI.StepLabel, null, label))))
        ),
        panel,
        h(MUI.Stack, { direction: 'row', justifyContent: 'space-between', sx: { mt: 2 } },
            h(MUI.Button, { variant: 'outlined', disabled: step === 0 || saving, onClick: () => setStep((current) => current - 1) }, 'Back'),
            step === 0
                ? h(MUI.Button, { variant: 'contained', disabled: saving, onClick: async () => { if (await saveProfile()) setStep(1); } }, 'Save and continue')
                : step === 1
                    ? h(MUI.Stack, { direction: 'row', spacing: 1 },
                        h(MUI.Button, { variant: 'text', disabled: saving, onClick: () => setStep(2) }, 'Skip integrations'),
                        h(MUI.Button, { variant: 'contained', disabled: saving, onClick: async () => { if (await saveIntegrations()) setStep(2); } }, 'Save and continue')
                    )
                    : h(MUI.Button, { variant: 'contained', color: 'success', disabled: saving, onClick: finish, startIcon: h(MaterialIcon, { name: 'lock' }) }, saving ? 'Finishing…' : 'Complete installation')
        ),
        saving ? h(MUI.LinearProgress, { sx: { mt: 2 } }) : null
    );
}
