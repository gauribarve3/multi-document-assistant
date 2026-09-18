import UserAvatar from './UserAvatar';

export default function Sidebar({
  activeUser,
  userDropdownOpen, setUserDropdownOpen,
  logout,
  createNewChat,
  activeTab, setActiveTab,
  chatSessions,
  activeSession, setActiveSession,
  setSelectedMessageSources,
  deleteSession,
}) {
  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon">🧠</div>
        <span className="sidebar-logo-text">DocAssist</span>
      </div>

      {/* Current workspace / logout */}
      <div className="user-switcher">
        <button onClick={() => setUserDropdownOpen(!userDropdownOpen)} className="user-switcher-btn">
          {activeUser && <UserAvatar user={activeUser} size={24} />}
          <span style={{ flex: 1, textAlign: 'left', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {activeUser ? activeUser.name : 'Select User'}
          </span>
          <span style={{ fontSize: 9, opacity: 0.7 }}>▼</span>
        </button>

        {userDropdownOpen && (
          <div className="user-dropdown">
            <button onClick={logout} className="user-dropdown-item">
              <span style={{ fontSize: 15 }}>🔒</span>
              <span>Log out / switch workspace</span>
            </button>
          </div>
        )}
      </div>

      {/* New Chat Button */}
      <button onClick={createNewChat} className="btn-new-chat">
        <span style={{ fontSize: 15, fontWeight: 800 }}>+</span> New chat
      </button>

      {/* Navigation Tabs */}
      <nav className="sidebar-nav">
        <button onClick={() => setActiveTab('chat')} className={`nav-item ${activeTab === 'chat' ? 'active' : ''}`}>
          <span className="nav-icon">💬</span>
          <span>Explore Chat</span>
        </button>
        <button onClick={() => setActiveTab('ingest')} className={`nav-item ${activeTab === 'ingest' ? 'active' : ''}`}>
          <span className="nav-icon">📥</span>
          <span>Ingest Source</span>
        </button>
        <button onClick={() => setActiveTab('dashboard')} className={`nav-item ${activeTab === 'dashboard' ? 'active' : ''}`}>
          <span className="nav-icon">📊</span>
          <span>Dashboard</span>
        </button>
      </nav>

      {/* Chat History List */}
      <div className="chat-history">
        <div className="chat-history-label">History</div>
        {chatSessions.length === 0 ? (
          <div style={{ color: 'var(--text-muted)', fontSize: 11, textAlign: 'center', padding: '16px 8px' }}>
            No chats yet.
          </div>
        ) : (
          chatSessions.map(s => (
            <div
              key={s.id}
              onClick={() => { setActiveSession(s); setSelectedMessageSources(null); }}
              className={`chat-history-item ${activeSession?.id === s.id ? 'active' : ''}`}
            >
              <span style={{ fontSize: 13, flexShrink: 0 }}>💬</span>
              <span className="chat-history-title">{s.title}</span>
              <button
                onClick={e => { e.stopPropagation(); deleteSession(s.id); }}
                className="chat-delete-btn"
                title="Delete chat"
              >
                ×
              </button>
            </div>
          ))
        )}
      </div>

      {/* Footer */}
      <div className="sidebar-footer">
        {activeUser && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <UserAvatar user={activeUser} size={30} />
            <div style={{ minWidth: 0, flex: 1 }}>
              <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-primary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{activeUser.name}</div>
              <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>Secure Workspace</div>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
