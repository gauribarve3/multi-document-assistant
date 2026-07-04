import React, { useState, useEffect, useRef } from 'react';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

// ─── Avatar colors for users ─────────────────────────────────────────────────
const AVATAR_COLORS = ['#8C74A1', '#CEB0CB', '#A38EB2', '#CEB0CB', '#F6F5F6'];
const DEFAULT_USERS = [
  { name: 'Arjun', avatar_color: '#8C74A1' },
  { name: 'Bhavna', avatar_color: '#A38EB2' },
  { name: 'Chirag', avatar_color: '#CEB0CB' },
];

// ─── Source type icons ────────────────────────────────────────────────────────
const SOURCE_ICONS = { PDF: '📄', WEB: '🌐', YOUTUBE: '▶️', AUDIO: '🎙️', IMAGE: '🖼️', CSV: '📊', JSON: '📋' };

function UserAvatar({ user, size = 32 }) {
  const safeUser = user || { name: 'User', avatar_color: '#8C74A1' };
  const initials = (safeUser.name || 'U')
    .split(' ')
    .filter(Boolean)
    .map(w => w[0])
    .join('')
    .toUpperCase()
    .slice(0, 2) || 'U';
  return (
    <div 
      className="avatar"
      style={{
        width: size,
        height: size,
        background: safeUser.avatar_color || '#8C74A1',
        fontSize: size * 0.38,
      }}
    >
      {initials}
    </div>
  );
}

export default function App() {
  // ── Tabs ──────────────────────────────────────────────────────────────────
  const [activeTab, setActiveTab] = useState('chat');

  // ── Users ────────────────────────────────────────────────────────────────
  const [users, setUsers] = useState([]);
  const [activeUser, setActiveUser] = useState(null);
  const [userDropdownOpen, setUserDropdownOpen] = useState(false);
  const [newUserName, setNewUserName] = useState('');

  // ── Chat sessions ─────────────────────────────────────────────────────────
  const [chatSessions, setChatSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);

  // ── Chat UI ───────────────────────────────────────────────────────────────
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [selectedMessageSources, setSelectedMessageSources] = useState(null);
  const [activeRightTab, setActiveRightTab] = useState('sources');
  const [expandedReasoning, setExpandedReasoning] = useState({});
  const [expandedCritique, setExpandedCritique] = useState({});
  const chatEndRef = useRef(null);

  // ── Documents / Ingest ────────────────────────────────────────────────────
  const [documents, setDocuments] = useState([]);
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadType, setUploadType] = useState('PDF');
  const [uploadTitle, setUploadTitle] = useState('');
  const [urlInput, setUrlInput] = useState('');
  const [urlType, setUrlType] = useState('WEB');
  const [urlTitle, setUrlTitle] = useState('');
  const [ingestLoading, setIngestLoading] = useState(false);
  const [deleteConfirmId, setDeleteConfirmId] = useState(null);

  // ── Dashboard stats ───────────────────────────────────────────────────────
  const [stats, setStats] = useState({ total_documents: 0, duplicate_documents: 0, pii_redacted_documents: 0, modality_distribution: {} });
  const [dupLogs, setDupLogs] = useState([]);

  // ── Global alert ──────────────────────────────────────────────────────────
  const [alert, setAlert] = useState(null);

  // Guard against React 18 StrictMode double-invocation of useEffect
  const seedingDone = useRef(false);

  // ─────────────────────────────────────────────────────────────────────────
  // INITIALIZATION
  // ─────────────────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!seedingDone.current) {
      seedingDone.current = true;
      initUsers();
    }
  }, []);

  useEffect(() => {
    if (activeUser) {
      fetchDocuments();
      fetchChatSessions();
      fetchStats();
      fetchDupLogs();
    }
  }, [activeUser]);

  useEffect(() => {
    if (activeSession) fetchMessages(activeSession.id);
    else setChatMessages([]);
  }, [activeSession]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages]);

  // ─────────────────────────────────────────────────────────────────────────
  // HELPERS
  // ─────────────────────────────────────────────────────────────────────────
  const showAlert = (message, type = 'success') => {
    setAlert({ message, type });
    setTimeout(() => setAlert(null), 5000);
  };

  // ─────────────────────────────────────────────────────────────────────────
  // USER MANAGEMENT
  // ─────────────────────────────────────────────────────────────────────────
  const initUsers = async () => {
    try {
      const res = await fetch(`${API_URL}/users`);
      let data = await res.json();
      if (!Array.isArray(data) || data.length === 0) {
        // Seed default users only when none exist
        const created = [];
        for (const u of DEFAULT_USERS) {
          const r = await fetch(`${API_URL}/users`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(u)
          });
          if (r.ok) created.push(await r.json());
        }
        data = created;
      }
      // Deduplicate by id
      const seen = new Set();
      const unique = data.filter(u => { if (seen.has(u.id)) return false; seen.add(u.id); return true; });
      setUsers(unique);
      setActiveUser(unique[0]);
    } catch (err) {
      console.error('Failed to initialize users', err);
    }
  };

  const createUser = async () => {
    if (!newUserName.trim()) return;
    const color = AVATAR_COLORS[users.length % AVATAR_COLORS.length];
    try {
      const res = await fetch(`${API_URL}/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: newUserName.trim(), avatar_color: color })
      });
      const user = await res.json();
      setUsers(prev => [...prev, user]);
      setActiveUser(user);
      setNewUserName('');
      setUserDropdownOpen(false);
      showAlert(`User "${user.name}" created!`);
    } catch (err) {
      showAlert('Failed to create user', 'error');
    }
  };

  const switchUser = (user) => {
    setActiveUser(user);
    setActiveSession(null);
    setChatMessages([]);
    setSelectedMessageSources(null);
    setUserDropdownOpen(false);
  };

  // ─────────────────────────────────────────────────────────────────────────
  // CHAT SESSIONS
  // ─────────────────────────────────────────────────────────────────────────
  const fetchChatSessions = async () => {
    if (!activeUser) return;
    try {
      const res = await fetch(`${API_URL}/users/${activeUser.id}/chats`);
      const data = await res.json();
      if (Array.isArray(data)) {
        setChatSessions(data);
        if (data.length > 0 && !activeSession) setActiveSession(data[0]);
      }
    } catch (err) { console.error(err); }
  };

  const createNewChat = async () => {
    if (!activeUser) return;
    try {
      const res = await fetch(`${API_URL}/users/${activeUser.id}/chats`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: 'New Chat' })
      });
      const session = await res.json();
      setChatSessions(prev => [session, ...prev]);
      setActiveSession(session);
      setChatMessages([]);
      setSelectedMessageSources(null);
      setActiveTab('chat');
    } catch (err) {
      showAlert('Failed to create chat session', 'error');
    }
  };

  const deleteSession = async (sessionId) => {
    if (!activeUser) return;
    try {
      await fetch(`${API_URL}/users/${activeUser.id}/chats/${sessionId}`, { method: 'DELETE' });
      setChatSessions(prev => prev.filter(s => s.id !== sessionId));
      if (activeSession?.id === sessionId) {
        setActiveSession(null);
        setChatMessages([]);
      }
      showAlert('Conversation deleted');
    } catch (err) { showAlert('Failed to delete chat', 'error'); }
  };

  const fetchMessages = async (sessionId) => {
    if (!activeUser) return;
    try {
      const res = await fetch(`${API_URL}/users/${activeUser.id}/chats/${sessionId}/messages`);
      const data = await res.json();
      if (Array.isArray(data)) {
        const mapped = data.map(m => ({
          role: m.role,
          content: m.content,
          sources: m.sources_json || null,
          id: m.id
        }));
        setChatMessages(mapped);
      }
    } catch (err) { console.error(err); }
  };

  // ─────────────────────────────────────────────────────────────────────────
  // CHAT QUERY
  // ─────────────────────────────────────────────────────────────────────────
  const sendMessage = async (e, directQuery = null) => {
    if (e) e?.preventDefault();
    const query = directQuery !== null ? directQuery : chatInput;
    if (!query.trim() || !activeUser) return;

    // Ensure we have an active session
    let sessionId = activeSession?.id;
    if (!sessionId) {
      try {
        const res = await fetch(`${API_URL}/users/${activeUser.id}/chats`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: 'New Chat' })
        });
        const session = await res.json();
        setChatSessions(prev => [session, ...prev]);
        setActiveSession(session);
        sessionId = session.id;
      } catch (err) {
        showAlert('Failed to create session', 'error');
        return;
      }
    }

    const userMsg = { role: 'user', content: query, id: Date.now() + '-u' };
    setChatMessages(prev => [...prev, userMsg]);
    if (directQuery === null) setChatInput('');
    setChatLoading(true);

    try {
      const res = await fetch(`${API_URL}/chat/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query,
          user_id: activeUser.id,
          session_id: sessionId,
        })
      });

      if (!res.ok) throw new Error('Query failed');
      const data = await res.json();

      // Build sources list from contributions
      const sources = data.source_contributions?.map(sc => ({
        document_title: sc.document_title,
        contribution_percentage: sc.contribution_percentage
      })) || [];

      const assistantMsg = {
        role: 'assistant',
        content: data.answer,
        sources,
        citations: data.citations,
        is_refused: data.is_refused,
        from_cache: data.from_cache || false,
        id: Date.now() + '-a',
        // Agentic pipeline data:
        clarification: data.clarification,
        reasoning_chain: data.reasoning_chain,
        credibility_badges: data.credibility_badges,
        gap_detection: data.gap_detection,
        critique_report: data.critique_report,
        original_answer: data.original_answer,
        answer_diff: data.answer_diff,
        agent_logs: data.agent_logs,
      };
      setChatMessages(prev => [...prev, assistantMsg]);
      setSelectedMessageSources(assistantMsg);
      setActiveRightTab('sources');

      // Update session title in sidebar
      setChatSessions(prev => prev.map(s =>
        s.id === sessionId ? { ...s, title: query.slice(0, 60) + (query.length > 60 ? '...' : '') } : s
      ));
    } catch (err) {
      setChatMessages(prev => [...prev, {
        role: 'assistant',
        content: 'Failed to compile a response from the AI model.',
        sources: null,
        id: Date.now() + '-err',
        is_error: true
      }]);
    } finally {
      setChatLoading(false);
    }
  };

  // ─────────────────────────────────────────────────────────────────────────
  // DOCUMENTS
  // ─────────────────────────────────────────────────────────────────────────
  const fetchDocuments = async () => {
    if (!activeUser) return;
    try {
      const res = await fetch(`${API_URL}/documents?user_id=${activeUser.id}`);
      const data = await res.json();
      if (Array.isArray(data)) setDocuments(data);
    } catch (err) { console.error(err); }
  };

  const fetchStats = async () => {
    if (!activeUser) return;
    try {
      const res = await fetch(`${API_URL}/analytics/stats?user_id=${activeUser.id}`);
      const data = await res.json();
      if (data?.total_documents !== undefined) setStats(data);
    } catch (err) { console.error(err); }
  };

  const fetchDupLogs = async () => {
    try {
      const res = await fetch(`${API_URL}/duplicates/logs`);
      const data = await res.json();
      if (Array.isArray(data)) setDupLogs(data);
    } catch (err) { console.error(err); }
  };

  // ── Polling helper for async ingestion ────────────────────────────────────
  const pollIngestionStatus = (docId, docTitle) => {
    const interval = setInterval(async () => {
      try {
        const res = await fetch(`${API_URL}/documents/${docId}/status`);
        if (!res.ok) { clearInterval(interval); return; }
        const data = await res.json();
        if (data.ingestion_status === 'COMPLETED') {
          clearInterval(interval);
          showAlert(`\u2705 '${docTitle}' processed successfully!`);
          fetchDocuments();
          fetchStats();
        } else if (data.ingestion_status === 'FAILED') {
          clearInterval(interval);
          showAlert(`\u274C '${docTitle}' ingestion failed: ${data.ingestion_error || 'Unknown error'}`, 'error');
          fetchDocuments();
        }
      } catch {
        clearInterval(interval);
      }
    }, 2000);
    // Safety stop after 5 minutes
    setTimeout(() => clearInterval(interval), 300000);
  };

  const handleFileUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile) return showAlert('Please select a file', 'error');
    if (!activeUser) return showAlert('Please select a user first', 'error');
    setIngestLoading(true);
    const formData = new FormData();
    formData.append('file', uploadFile);
    formData.append('source_type', uploadType);
    formData.append('title', uploadTitle || uploadFile.name);
    formData.append('user_id', activeUser.id);
    formData.append('publication_date', new Date().toISOString().split('T')[0]);
    formData.append('language', 'en');
    try {
      const res = await fetch(`${API_URL}/documents/upload`, { method: 'POST', body: formData });
      const data = await res.json();
      if (res.ok) {
        showAlert(`'${data.title}' queued for processing...`);
        setUploadFile(null); setUploadTitle('');
        fetchDocuments();
        // Start polling for completion
        if (data.ingestion_status === 'PROCESSING') {
          pollIngestionStatus(data.id, data.title);
        } else {
          fetchStats();
        }
      } else {
        showAlert(data.detail || 'Upload failed', 'error');
      }
    } catch (err) { 
      showAlert('Upload failed', 'error'); 
    } finally { 
      setIngestLoading(false); 
    }
  };

  const handleUrlSubmit = async (e) => {
    e.preventDefault();
    if (!urlInput) return showAlert('Please enter a URL', 'error');
    if (!activeUser) return showAlert('Please select a user first', 'error');
    setIngestLoading(true);
    const formData = new FormData();
    formData.append('url', urlInput);
    formData.append('source_type', urlType);
    formData.append('title', urlTitle || 'Scraped Content');
    formData.append('user_id', activeUser.id);
    formData.append('publication_date', new Date().toISOString().split('T')[0]);
    formData.append('language', 'en');
    try {
      const res = await fetch(`${API_URL}/documents/url`, { method: 'POST', body: formData });
      const data = await res.json();
      if (res.ok) {
        showAlert('URL content queued for processing...');
        setUrlInput(''); setUrlTitle('');
        fetchDocuments();
        if (data.ingestion_status === 'PROCESSING') {
          pollIngestionStatus(data.id, data.title);
        } else {
          fetchStats();
        }
      } else {
        showAlert(data.detail || 'URL ingestion failed', 'error');
      }
    } catch (err) { 
      showAlert('URL ingestion failed', 'error'); 
    } finally { 
      setIngestLoading(false); 
    }
  };

  const handleDeleteDoc = async (id) => {
    try {
      const res = await fetch(`${API_URL}/documents/${id}`, { method: 'DELETE' });
      if (res.ok) { 
        showAlert('Document deleted successfully'); 
        fetchDocuments(); 
        fetchStats(); 
      } else {
        showAlert('Failed to delete document', 'error');
      }
    } catch (err) { 
      showAlert('Delete failed', 'error'); 
    }
  };

  // Quick suggestion trigger helper
  const handleSuggestionClick = (queryText) => {
    setChatInput(queryText);
  };

  // ─────────────────────────────────────────────────────────────────────────
  // RENDER
  // ─────────────────────────────────────────────────────────────────────────
  return (
    <div className="app-shell">
      {/* ─── LEFT SIDEBAR ─── */}
      <aside className="sidebar">
        <div className="sidebar-logo">
          <div className="sidebar-logo-icon">🧠</div>
          <span className="sidebar-logo-text">DocAssist</span>
        </div>

        {/* User Switcher Dropdown */}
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
              {users.map(u => (
                <button key={u.id} onClick={() => switchUser(u)} className={`user-dropdown-item ${activeUser?.id === u.id ? 'active' : ''}`}>
                  <UserAvatar user={u} size={20} />
                  <span>{u.name}</span>
                  {activeUser?.id === u.id && <span style={{ marginLeft: 'auto', color: 'var(--accent-soft)' }}>✓</span>}
                </button>
              ))}
              <div className="user-dropdown-divider" />
              <div className="user-dropdown-add">
                <input 
                  value={newUserName} 
                  onChange={e => setNewUserName(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && createUser()}
                  placeholder="New user name..." 
                  className="input-sm"
                />
                <button onClick={createUser} className="btn-icon-sm">+</button>
              </div>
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

      {/* ─── MAIN CONTENT AREA ─── */}
      <main className="main-content">
        
        {/* ════════════════════════════════════════════════════════════ CHAT TAB */}
        {activeTab === 'chat' && (
          <div style={{ display: 'flex', flex: 1, height: '100%', overflow: 'hidden' }}>
            <div className="chat-area" style={{ flex: 1 }}>
              
              {/* Messages Container */}
              <div className="messages-container">
                {chatMessages.length === 0 ? (
                  <div className="chat-hero">
                    <div className="chat-hero-orb">💜</div>
                    <div className="chat-hero-greeting">Hello, {activeUser ? activeUser.name : 'Jackson'}</div>
                    <div className="chat-hero-subtitle">How can I assist you today?</div>
                    <p className="chat-hero-hint">
                      I can answer questions based exclusively on the corpus of files, documents, and web URLs you have ingested for this workspace session.
                    </p>

                    <div className="suggestion-grid">
                      <div 
                        onClick={() => handleSuggestionClick("Synthesize the main key metrics from our ingested records.")}
                        className="suggestion-card"
                      >
                        <div className="suggestion-icon">📊</div>
                        <div className="suggestion-title">Synthesize Data</div>
                        <div className="suggestion-desc">Analyze and summarize numerical tables and reports.</div>
                      </div>
                      <div 
                        onClick={() => handleSuggestionClick("What are the key points in the documents we uploaded?")}
                        className="suggestion-card"
                      >
                        <div className="suggestion-icon">💡</div>
                        <div className="suggestion-title">Creative Brainstorm</div>
                        <div className="suggestion-desc">Draft structured overviews or key concept bullet points.</div>
                      </div>
                      <div 
                        onClick={() => handleSuggestionClick("Check facts and outline conflicting information in sources.")}
                        className="suggestion-card"
                      >
                        <div className="suggestion-icon">🔨</div>
                        <div className="suggestion-title">Check Facts</div>
                        <div className="suggestion-desc">Identify direct matching quotes and source transparency metrics.</div>
                      </div>
                    </div>
                  </div>
                ) : (
                  chatMessages.map((msg) => (
                    <div key={msg.id} className={`message-row ${msg.role === 'user' ? 'user' : ''}`}>
                      <div className="message-avatar">
                        {msg.role === 'user' ? (
                          activeUser ? activeUser.name[0].toUpperCase() : 'U'
                        ) : '🤖'}
                      </div>
                      <div className="message-body">
                        <div className={`bubble ${msg.role === 'user' ? 'user' : msg.is_error ? 'error' : 'assistant'}`}>
                          {msg.content}
                          {msg.from_cache && (
                            <span className="cache-badge" title="Served from semantic cache">⚡ Cached</span>
                          )}
                        </div>

                        {/* Clarification Agent Card */}
                        {msg.role === 'assistant' && msg.clarification && msg.clarification.is_ambiguous && (
                          <div className="clarification-card">
                            <div className="clarification-title">
                              <span>🔍 Ambiguity Detected by Clarification Agent</span>
                            </div>
                            <div className="clarification-text">
                              {msg.clarification.clarification_question}
                            </div>
                            {msg.clarification.suggested_options && msg.clarification.suggested_options.length > 0 && (
                              <div className="clarification-options">
                                {msg.clarification.suggested_options.map((opt, i) => (
                                  <button
                                    key={i}
                                    className="clarification-opt-btn"
                                    onClick={() => sendMessage(null, opt)}
                                  >
                                    Option {i + 1}: {opt}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        )}

                        {/* Gap Detection / Web Ingestion Alert */}
                        {msg.role === 'assistant' && msg.gap_detection && msg.gap_detection.sources_ingested && msg.gap_detection.sources_ingested.length > 0 && (
                          <div className="gap-ingest-alert">
                            <div className="gap-alert-header">
                              🌐 Autonomous Source Gap Filled
                            </div>
                            <div className="gap-alert-detail">
                              Detected insufficient local corpus details. Searched public web for <strong>"{msg.gap_detection.search_query_used}"</strong> and autonomously ingested resources:
                            </div>
                            <div className="gap-alert-sources">
                              {msg.gap_detection.sources_ingested.map((title, idx) => (
                                <span key={idx} className="gap-source-tag">
                                  📥 {title}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Gap Detection - Insufficient Knowledge but No Web Ingestion */}
                        {msg.role === 'assistant' && msg.gap_detection && msg.gap_detection.insufficient_confidence && (!msg.gap_detection.sources_ingested || msg.gap_detection.sources_ingested.length === 0) && (
                          <div className="gap-ingest-alert" style={{ background: 'rgba(239, 68, 68, 0.05)', borderColor: 'rgba(239, 68, 68, 0.2)' }}>
                            <div className="gap-alert-header" style={{ color: '#f87171' }}>
                              ⚠️ Knowledge Gap Detected
                            </div>
                            <div className="gap-alert-detail">
                              Corpus insufficient: {msg.gap_detection.gap_reason}. Attempted web ingestion but no relevant sources were found.
                            </div>
                          </div>
                        )}

                        {/* Agentic pipeline toggles & accordions */}
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '4px' }}>
                          {/* Sources Button */}
                          {msg.role === 'assistant' && msg.sources && msg.sources.length > 0 && (
                            <button 
                              onClick={() => setSelectedMessageSources(selectedMessageSources?.id === msg.id ? null : msg)}
                              className="sources-toggle"
                            >
                              📚 {msg.sources.length} sources {selectedMessageSources?.id === msg.id ? '▲' : '▼'}
                            </button>
                          )}

                          {/* Reasoning Chain Toggle */}
                          {msg.role === 'assistant' && msg.reasoning_chain && msg.reasoning_chain.steps && msg.reasoning_chain.steps.length > 0 && (
                            <button
                              onClick={() => setExpandedReasoning(prev => ({ ...prev, [msg.id]: !prev[msg.id] }))}
                              className="reasoning-toggle"
                            >
                              🧠 Reasoning Plan {expandedReasoning[msg.id] ? '▲' : '▼'}
                            </button>
                          )}

                          {/* Critique Toggle */}
                          {msg.role === 'assistant' && msg.critique_report && (msg.critique_report.self_corrected || (msg.critique_report.issues_found && msg.critique_report.issues_found.length > 0)) && (
                            <button
                              onClick={() => setExpandedCritique(prev => ({ ...prev, [msg.id]: !prev[msg.id] }))}
                              className="critique-toggle"
                            >
                              🛡️ Critique & Correction {expandedCritique[msg.id] ? '▲' : '▼'}
                            </button>
                          )}
                        </div>

                        {/* Reasoning Chain Expanded Area */}
                        {msg.role === 'assistant' && msg.reasoning_chain && expandedReasoning[msg.id] && (
                          <div className="reasoning-chain-box">
                            <div className="reasoning-chain-header">
                              <span>Multi-Hop Reasoning Plan</span>
                              <span style={{ fontSize: 10, opacity: 0.6 }}>{msg.reasoning_chain.steps.length} Steps</span>
                            </div>
                            <div className="reasoning-steps-list">
                              {msg.reasoning_chain.steps.map((step, idx) => (
                                <div key={idx} className="reasoning-step-item">
                                  <div className="reasoning-step-dot" />
                                  <div className="reasoning-step-q">Step {step.step_index}: {step.sub_query}</div>
                                  {step.retrieved_evidence && step.retrieved_evidence.length > 0 && (
                                    <div className="reasoning-step-evidence">
                                      {step.retrieved_evidence.map((ev, i) => (
                                        <div key={i}>• {ev}</div>
                                      ))}
                                    </div>
                                  )}
                                  <div className="reasoning-step-syn">{step.synthesis}</div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Critique Report Expanded Area */}
                        {msg.role === 'assistant' && msg.critique_report && expandedCritique[msg.id] && (
                          <div className="critique-box">
                            <div className="critique-header">
                              <span>Self-Correction Pipeline Audit</span>
                              <span className={`agent-badge`} style={{ margin: 0, background: msg.critique_report.self_corrected ? 'rgba(16,185,129,0.15)' : 'rgba(255,255,255,0.05)', color: msg.critique_report.self_corrected ? '#34d399' : 'var(--text-muted)' }}>
                                {msg.critique_report.self_corrected ? 'Auto-Corrected' : 'No Changes'}
                              </span>
                            </div>
                            {msg.critique_report.critique_feedback && (
                              <div className="critique-feedback-text">
                                <strong>Feedback:</strong> {msg.critique_report.critique_feedback}
                              </div>
                            )}

                            {/* Diff View */}
                            {msg.answer_diff && msg.answer_diff.length > 0 && (
                              <div className="critique-diff-container">
                                <div className="critique-diff-title">Refinement Diff:</div>
                                <div className="critique-diff-view">
                                  {msg.answer_diff.map((entry, idx) => {
                                    if (entry.operation === 'delete') {
                                      return <span key={idx} className="diff-del">{entry.text}</span>;
                                    } else if (entry.operation === 'insert') {
                                      return <span key={idx} className="diff-ins">{entry.text}</span>;
                                    } else {
                                      return <span key={idx}>{entry.text}</span>;
                                    }
                                  })}
                                </div>
                              </div>
                            )}

                            {/* Issues Found */}
                            {msg.critique_report.issues_found && msg.critique_report.issues_found.length > 0 && (
                              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                                <div className="critique-diff-title">Detected Issues:</div>
                                {msg.critique_report.issues_found.map((issue, idx) => (
                                  <div key={idx} className="critique-issue-item">
                                    <span className={`critique-issue-sev ${issue.severity.toLowerCase()}`}>
                                      {issue.severity}
                                    </span>
                                    <div>
                                      <strong>{issue.issue_type}:</strong> {issue.description}
                                      {issue.offending_text && (
                                        <div style={{ color: 'var(--text-muted)', fontSize: 10, marginTop: 2 }}>
                                          Offending text: <em>"{issue.offending_text}"</em>
                                        </div>
                                      )}
                                    </div>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  ))
                )}

                {chatLoading && (
                  <div className="message-row">
                    <div className="message-avatar">🤖</div>
                    <div className="message-body">
                      <div className="bubble assistant">
                        <div className="typing-indicator">
                          <div className="typing-dot" />
                          <div className="typing-dot" />
                          <div className="typing-dot" />
                        </div>
                      </div>
                    </div>
                  </div>
                )}
                <div ref={chatEndRef} />
              </div>

              {/* Input Area */}
              <div className="chat-input-area">
                <form onSubmit={sendMessage} className="chat-input-wrapper">
                  <input 
                    value={chatInput} 
                    onChange={e => setChatInput(e.target.value)}
                    placeholder={activeUser ? `Ask ${activeUser.name}'s knowledge base...` : 'Select a user to start chatting...'}
                    disabled={chatLoading || !activeUser}
                    className="chat-input"
                  />
                  <button 
                    type="submit" 
                    disabled={chatLoading || !chatInput.trim() || !activeUser} 
                    className="chat-send-btn"
                  >
                    ↑
                  </button>
                </form>
                <div className="chat-input-hint">
                  DocAssist can only reference documents added by the current user workspace.
                </div>
              </div>
            </div>

            {/* ─── RIGHT SOURCES UTILITY PANEL ─── */}
            <aside className="sources-panel">
              {/* Tab Bar */}
              <div className="panel-tab-bar">
                <button
                  onClick={() => setActiveRightTab('sources')}
                  className={`panel-tab-btn ${activeRightTab === 'sources' ? 'active' : ''}`}
                >
                  📚 Source Grounding
                </button>
                <button
                  onClick={() => setActiveRightTab('audit')}
                  className={`panel-tab-btn ${activeRightTab === 'audit' ? 'active' : ''}`}
                  disabled={!selectedMessageSources?.agent_logs}
                >
                  ⚙️ Agent Trail
                </button>
              </div>

              <div className="sources-panel-body">
                {!selectedMessageSources ? (
                  <div className="panel-empty">
                    <div className="panel-empty-icon">📂</div>
                    <div className="panel-empty-text">
                      Click the "sources" toggle below any AI response to inspect the source metadata and supporting quotes retrieved from the index.
                    </div>
                  </div>
                ) : activeRightTab === 'sources' ? (
                  selectedMessageSources.sources && selectedMessageSources.sources.length > 0 ? (
                    <>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 12, fontWeight: 600 }}>
                        {selectedMessageSources.sources.length} active contributor{selectedMessageSources.sources.length > 1 ? 's' : ''}
                      </div>
                      {selectedMessageSources.sources.map((src, i) => {
                        const badge = selectedMessageSources.credibility_badges?.[src.document_title];
                        return (
                          <div key={i} className="source-card">
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 4 }}>
                              <div className="source-card-title">{src.document_title}</div>
                              {badge && (
                                <span className={`credibility-badge ${badge.tier.toLowerCase().replace('+', '-plus')}`} title={`Credibility Score: ${badge.score}`}>
                                  {badge.tier}
                                </span>
                              )}
                            </div>
                            <div className="source-card-meta">
                              <span className="source-card-type">{src.source_type || 'Source File'}</span>
                              <span className="source-card-pct">{src.contribution_percentage?.toFixed(0)}%</span>
                            </div>
                            <div className="source-progress-track">
                              <div className="source-progress-fill" style={{ width: `${src.contribution_percentage}%` }} />
                            </div>
                            {badge && badge.factors && badge.factors.length > 0 && (
                              <div className="credibility-factors">
                                {badge.factors.map((f, idx) => (
                                  <span key={idx}>• {f}</span>
                                ))}
                                {badge.resolved_domain && (
                                  <span style={{ fontSize: 9, opacity: 0.8 }}>Domain: {badge.resolved_domain}</span>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}

                      {selectedMessageSources.citations && selectedMessageSources.citations.length > 0 && (
                        <div className="citation-section">
                          <div className="citation-label">Supporting Excerpts</div>
                          {selectedMessageSources.citations.map((cit, i) => (
                            <div key={i} className="citation-item">
                              <div className="citation-doc">↳ {cit.document_title}</div>
                              <div className="citation-text">"{cit.supporting_excerpt}"</div>
                            </div>
                          ))}
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="panel-empty">
                      <div className="panel-empty-icon">🧐</div>
                      <div className="panel-empty-text">No grounded sources contributed to this specific message response.</div>
                    </div>
                  )
                ) : (
                  /* activeRightTab === 'audit' */
                  selectedMessageSources.agent_logs && selectedMessageSources.agent_logs.length > 0 ? (
                    <div className="audit-list">
                      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 8, fontWeight: 600 }}>
                        Pipeline Execution Trace ({selectedMessageSources.agent_logs.length} operations)
                      </div>
                      {selectedMessageSources.agent_logs.map((log, i) => (
                        <div key={i} className="audit-log-card">
                          <div className="audit-log-header">
                            <span className="audit-log-agent">🤖 {log.agent_name}</span>
                            <span className="audit-log-duration">{log.duration_ms} ms</span>
                          </div>
                          <div className="audit-log-action">{log.action}</div>
                          <div className="audit-log-desc">
                            <strong>In:</strong> {log.input_summary}<br/>
                            <strong>Out:</strong> {log.output_summary}
                          </div>
                          {log.reasoning && (
                            <div className="audit-log-reasoning">
                              {log.reasoning}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="panel-empty">
                      <div className="panel-empty-icon">⚙️</div>
                      <div className="panel-empty-text">No execution logs available for this message.</div>
                    </div>
                  )
                )}
              </div>

              <div className="sources-panel-footer">
                {activeUser && (
                  <>
                    <div className="panel-kb-label">Grounded Corpus Size</div>
                    <div className="panel-kb-count">
                      {documents.filter(d => !d.is_duplicate).length} Document{documents.filter(d => !d.is_duplicate).length !== 1 ? 's' : ''}
                    </div>
                  </>
                )}
              </div>
            </aside>
          </div>
        )}

        {/* ════════════════════════════════════════════════════════════ INGEST TAB */}
        {activeTab === 'ingest' && (
          <div className="tab-page">
            <div className="page-header">
              <h2 className="page-title">Ingest Corpus Sources</h2>
              <div className="page-subtitle">heterogeneous upload workspace matching your current identity credentials</div>
            </div>

            {activeUser && (
              <div className="user-banner">
                <UserAvatar user={activeUser} size={36} />
                <div>
                  <div className="user-banner-text">Target Directory: {activeUser.name}'s Scope</div>
                  <div className="user-banner-sub">Documents loaded here will be partitioned from other user database spaces.</div>
                </div>
              </div>
            )}

            <div className="ingest-grid">
              {/* File upload */}
              <div className="glass-card">
                <div className="card-title">📄 Local File Ingestion</div>
                <form onSubmit={handleFileUpload} className="field-group">
                  <select 
                    value={uploadType} 
                    onChange={e => setUploadType(e.target.value)} 
                    className="input-field"
                  >
                    {Object.entries(SOURCE_ICONS).map(([t, ic]) => (
                      <option key={t} value={t}>{ic} {t} Format</option>
                    ))}
                  </select>
                  <input 
                    type="text" 
                    placeholder="Provide a custom identifier title (optional)" 
                    value={uploadTitle} 
                    onChange={e => setUploadTitle(e.target.value)} 
                    className="input-field" 
                  />
                  <input 
                    type="file" 
                    onChange={e => setUploadFile(e.target.files[0])} 
                    className="input-field"
                    style={{ cursor: 'pointer' }}
                  />
                  <button type="submit" disabled={ingestLoading} className="btn-primary">
                    {ingestLoading ? 'Uploading & Parsing...' : 'Parse Source'}
                  </button>
                </form>
              </div>

              {/* URL Ingestion */}
              <div className="glass-card">
                <div className="card-title">🌐 Web URL Ingestion</div>
                <form onSubmit={handleUrlSubmit} className="field-group">
                  <select 
                    value={urlType} 
                    onChange={e => setUrlType(e.target.value)} 
                    className="input-field"
                  >
                    <option value="WEB">🌐 Scrapable Web Page</option>
                    <option value="YOUTUBE">▶️ YouTube Transcript</option>
                    <option value="AUDIO">🎙️ MP3 Audio Transcript</option>
                  </select>
                  <input 
                    type="text" 
                    placeholder="Provide web document title" 
                    value={urlTitle} 
                    onChange={e => setUrlTitle(e.target.value)} 
                    className="input-field" 
                  />
                  <input 
                    type="url" 
                    placeholder="Enter valid source web address https://..." 
                    value={urlInput} 
                    onChange={e => setUrlInput(e.target.value)} 
                    className="input-field" 
                  />
                  <button type="submit" disabled={ingestLoading} className="btn-primary">
                    {ingestLoading ? 'Fetching content...' : 'Fetch Address'}
                  </button>
                </form>
              </div>
            </div>

            {/* Ingested Documents List */}
            <div className="glass-card">
              <div className="card-title">📂 Document Indexes ({documents.length})</div>
              {documents.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-state-icon">📭</div>
                  <div>No documents uploaded yet in {activeUser?.name}'s directory structure.</div>
                </div>
              ) : (
                <div className="doc-list">
                  {documents.map(doc => (
                    <div key={doc.id} className={`doc-item ${doc.ingestion_status === 'PROCESSING' ? 'doc-processing' : ''}`}>
                      <span className="doc-icon">{SOURCE_ICONS[doc.source_type] || '📄'}</span>
                      <div className="doc-info">
                        <div className="doc-title">{doc.title}</div>
                        <div className="doc-meta">
                          {doc.source_type} · Indexed on {new Date(doc.created_at).toLocaleDateString()}
                        </div>
                      </div>
                      {doc.ingestion_status === 'PROCESSING' && <span className="doc-badge badge-processing">⏳ Processing...</span>}
                      {doc.ingestion_status === 'FAILED' && <span className="doc-badge badge-failed">❌ Failed</span>}
                      {doc.is_duplicate && <span className="doc-badge badge-dup">Duplicate (Skipped vector generation)</span>}
                      {doc.pii_redacted && <span className="doc-badge badge-pii">PII Cleaned</span>}
                      {deleteConfirmId === doc.id ? (
                        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                          <button 
                            onClick={() => { handleDeleteDoc(doc.id); setDeleteConfirmId(null); }} 
                            className="doc-badge badge-failed" 
                            style={{ padding: '4px 8px', fontSize: 10, cursor: 'pointer', border: '1px solid rgba(239,68,68,0.3)' }}
                          >
                            ⚠️ Confirm Delete
                          </button>
                          <button 
                            onClick={() => setDeleteConfirmId(null)} 
                            className="doc-badge" 
                            style={{ padding: '4px 8px', fontSize: 10, cursor: 'pointer', background: 'rgba(255,255,255,0.1)', color: '#fff', border: '1px solid rgba(255,255,255,0.2)' }}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button onClick={() => setDeleteConfirmId(doc.id)} className="doc-delete" title="Purge document">🗑</button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* ════════════════════════════════════════════════════════════ DASHBOARD TAB */}
        {activeTab === 'dashboard' && (
          <div className="tab-page">
            <div className="page-header">
              <h2 className="page-title">Workspace Analytics</h2>
              <div className="page-subtitle">statistical indicators and duplication alerts mapped for your current login identity</div>
            </div>

            {/* Stats widgets */}
            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-icon">📄</div>
                <div className="stat-value" style={{ color: 'var(--text-primary)' }}>{stats.total_documents}</div>
                <div className="stat-label">Total Documents Ingested</div>
              </div>
              <div className="stat-card">
                <div className="stat-icon">🔁</div>
                <div className="stat-value" style={{ color: 'var(--accent-soft)' }}>{stats.duplicate_documents}</div>
                <div className="stat-label">Duplicates Filtered</div>
              </div>
              <div className="stat-card">
                <div className="stat-icon">🔒</div>
                <div className="stat-value" style={{ color: 'var(--accent-secondary)' }}>{stats.pii_redacted_documents}</div>
                <div className="stat-label">PII Redactions Applied</div>
              </div>
            </div>

            {/* Modality chart */}
            <div className="glass-card" style={{ marginBottom: 24 }}>
              <div className="card-title">Modality Distributions</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {Object.entries(stats.modality_distribution || {}).map(([type, count]) => {
                  const pct = stats.total_documents > 0 ? (count / stats.total_documents) * 100 : 0;
                  return count > 0 ? (
                    <div key={type} className="bar-chart-row">
                      <span className="bar-label">{SOURCE_ICONS[type]} {type}</span>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${pct}%` }} />
                      </div>
                      <span className="bar-count">{count}</span>
                    </div>
                  ) : null;
                })}
              </div>
            </div>

            {/* All registered system users */}
            <div className="glass-card">
              <div className="card-title">System User Workspaces</div>
              <div className="users-list">
                {users.map(u => (
                  <div key={u.id} className="user-row">
                    <UserAvatar user={u} size={28} />
                    <span className="user-row-name">{u.name}</span>
                    {activeUser?.id === u.id && <span className="user-row-active">ACTIVE IDENT</span>}
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </main>

      {/* ─── TOAST NOTIFICATION ─── */}
      {alert && (
        <div className={`toast ${alert.type === 'error' ? 'error' : 'success'}`}>
          {alert.message}
        </div>
      )}
    </div>
  );
}
