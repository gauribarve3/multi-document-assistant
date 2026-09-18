import UserAvatar from './UserAvatar';

export default function LoginScreen({
  authMode, setAuthMode,
  authName, setAuthName,
  authPassword, setAuthPassword,
  authConfirmPassword, setAuthConfirmPassword,
  authError, setAuthError,
  authLoading,
  handleAuthSubmit,
  users,
  alert,
}) {
  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="auth-logo">
          <div className="sidebar-logo-icon">🧠</div>
          <span className="sidebar-logo-text">DocAssist</span>
        </div>
        <div className="auth-subtitle">
          {authMode === 'login' ? 'Log in to your workspace' : 'Create a new password-protected workspace'}
        </div>

        <form onSubmit={handleAuthSubmit} className="field-group">
          <input
            type="text"
            placeholder="Workspace name"
            value={authName}
            onChange={e => setAuthName(e.target.value)}
            className="input-field"
            autoFocus
          />
          <input
            type="password"
            placeholder="Password"
            value={authPassword}
            onChange={e => setAuthPassword(e.target.value)}
            className="input-field"
          />
          {authMode === 'signup' && (
            <input
              type="password"
              placeholder="Confirm password"
              value={authConfirmPassword}
              onChange={e => setAuthConfirmPassword(e.target.value)}
              className="input-field"
            />
          )}
          {authError && <div className="auth-error">{authError}</div>}
          <button type="submit" disabled={authLoading} className="btn-primary">
            {authLoading ? 'Please wait...' : authMode === 'login' ? 'Log in' : 'Create workspace'}
          </button>
        </form>

        <button
          className="auth-mode-toggle"
          onClick={() => { setAuthMode(m => m === 'login' ? 'signup' : 'login'); setAuthError(''); }}
        >
          {authMode === 'login' ? "Don't have a workspace? Create one" : 'Already have a workspace? Log in'}
        </button>

        {users.length > 0 && (
          <div className="auth-existing-workspaces">
            <div className="auth-existing-label">Existing workspaces</div>
            <div className="auth-existing-list">
              {users.map(u => (
                <button key={u.id} className="auth-existing-item" onClick={() => { setAuthMode('login'); setAuthName(u.name); }}>
                  <UserAvatar user={u} size={20} />
                  <span>{u.name}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {alert && (
        <div className={`toast ${alert.type === 'error' ? 'error' : 'success'}`}>
          {alert.message}
        </div>
      )}
    </div>
  );
}
