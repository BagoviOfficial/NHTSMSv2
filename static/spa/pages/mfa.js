import { React, MUI, html, apiFetch } from '../api.js';
import { MaterialIcon } from '../components.js';

export function MfaChallengePage({ branding, onVerified, notify }) {
    const [token, setToken] = React.useState('');
    const [busy, setBusy] = React.useState(false);
    const [error, setError] = React.useState('');

    const submit = async (event) => {
        event.preventDefault();
        setError('');
        setBusy(true);
        try {
            const payload = await apiFetch('/api/v1/auth/mfa/verify/', {
                method: 'POST',
                body: { token: token.trim() },
            });
            onVerified(payload);
            if (notify) notify('Multi-factor authentication verified.', 'success');
        } catch (err) {
            setError(err.message || 'Verification failed. Please try again.');
            setToken('');
        } finally {
            setBusy(false);
        }
    };

    const signOut = async () => {
        try {
            await apiFetch('/api/v1/auth/logout/', { method: 'POST' });
            window.location.assign('/app/');
        } catch (err) {
            setError(err.message || 'Unable to sign out. Please retry.');
        }
    };

    return html`
        <${MUI.Box}
            sx=${{
                minHeight: '100vh',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                background: 'linear-gradient(135deg, #091E38 0%, #10315C 60%, #1B4A8A 100%)',
                p: 2,
            }}
        >
            <${MUI.Card} sx=${{ maxWidth: 460, width: '100%', p: 3, borderRadius: 4 }}>
                <${MUI.CardContent}>
                    <${MUI.Avatar} sx=${{ width: 64, height: 64, mx: 'auto', mb: 2, bgcolor: '#FFF3E0', color: '#FF8A00' }}>
                        <${MaterialIcon} name="verified_user" fontSize="large" />
                    </${MUI.Avatar}>
                    <${MUI.Typography} variant="h5" textAlign="center" color="primary.main">
                        Verify your identity
                    </${MUI.Typography}>
                    <${MUI.Typography} variant="body2" color="text.secondary" textAlign="center" sx=${{ mt: 1, mb: 2.5 }}>
                        ${branding?.sacco_name || 'Northern Highways Transporters SACCO'}
                        <br />
                        Enter the current 6-digit code from your authenticator app to complete sign-in.
                    </${MUI.Typography}>
                    ${error && html`<${MUI.Alert} severity="error" sx=${{ mb: 2 }}>${error}</${MUI.Alert}>`}
                    <form onSubmit=${submit}>
                        <${MUI.TextField}
                            label="Authenticator code"
                            value=${token}
                            onChange=${(event) => setToken(event.target.value.replace(/\\D/g, '').slice(0, 6))}
                            inputProps=${{ inputMode: 'numeric', pattern: '[0-9]{6}', maxLength: 6, autoComplete: 'one-time-code' }}
                            fullWidth
                            required
                            autoFocus
                            sx=${{ mb: 2 }}
                        />
                        <${MUI.Button} type="submit" variant="contained" size="large" fullWidth disabled=${busy || token.length !== 6}>
                            ${busy ? 'Verifying…' : 'Verify and continue'}
                        </${MUI.Button}>
                    </form>
                    <${MUI.Divider} sx=${{ my: 2 }} />
                    <${MUI.Button} color="inherit" fullWidth onClick=${signOut} startIcon=${html`<${MaterialIcon} name="logout" />`}>
                        Sign out
                    </${MUI.Button}>
                </${MUI.CardContent}>
            </${MUI.Card}>
        </${MUI.Box}>
    `;
}
