import { useState, useEffect, useRef } from 'react';

import { AVATAR_COLORS } from './constants';
import LoginScreen from './components/LoginScreen';
import Sidebar from './components/Sidebar';
import ChatPanel from './components/ChatPanel';
import SourcesPanel from './components/SourcesPanel';
import IngestPanel from './components/IngestPanel';
import DashboardPanel from './components/DashboardPanel';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

export default function App() {
  // ── Tabs ──────────────────────────────────────────────────────────────────
  const [activeTab, setActiveTab] = useState('chat');

  // ── Auth / Users ─────────────────────────────────────────────────────────
  const [authToken, setAuthToken] = useState(() => {
    try { return sessionStorage.getItem('docassist_token') || null; } catch { return null; }
  });
  const [activeUser, setActiveUser] = useState(null);
  const [users, setUsers] = useState([]); // public name/avatar list, for the login screen
  const [userDropdownOpen, setUserDropdownOpen] = useState(false);
  const [authName, setAuthName] = useState('');
  const [authPassword, setAuthPassword] = useState('');
  const [authConfirmPassword, setAuthConfirmPassword] = useState('');
  const [authMode, setAuthMode] = useState('login'); // 'login' | 'signup'
  const [authError, setAuthError] = useState('');
  const [authLoading, setAuthLoading] = useState(false);

  // ── Chat sessions ─────────────────────────────────────────────────────────
  const [chatSessions, setChatSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);

  // ── Chat UI ───────────────────────────────────────────────────────────────
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [pipelineStage, setPipelineStage] = useState(null);
  const [selectedMessageSources, setSelectedMessageSources] = useState(null);
  const [activeRightTab, setActiveRightTab] = useState('sources');
  const [expandedReasoning, setExpandedReasoning] = useState({});
  const [expandedCritique, setExpandedCritique] = useState({});
  const [expandedCitation, setExpandedCitation] = useState(null);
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
  const [queryAnalytics, setQueryAnalytics] = useState(null);
  const [flaggedFeedback, setFlaggedFeedback] = useState([]);

  // ── Global alert ──────────────────────────────────────────────────────────
  const [alert, setAlert] = useState(null);

  // Guard against React 18 StrictMode double-invocation of useEffect
  const seedingDone = useRef(false);
  const [copiedId, setCopiedId] = useState(null);
  const chatInputRef = useRef(null);

  // ─────────────────────────────────────────────────────────────────────────
  // INITIALIZATION
  // ─────────────────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!seedingDone.current) {
      seedingDone.current = true;
      // Restore an existing session (survives page refresh, not tab close)
      try {
        const saved = sessionStorage.getItem('docassist_session');
        if (saved) {
          const { token, user } = JSON.parse(saved);
          if (token && user) {
            setAuthToken(token);
            setActiveUser(user);
          }
        }
      } catch { /* ignore malformed/blocked storage */ }
      fetchWorkspaceList();
    }
  }, []);

  useEffect(() => {
    if (activeUser) {
      fetchDocuments();
      fetchChatSessions();
      fetchStats();
      fetchDupLogs();
      fetchQueryAnalytics();
      fetchFlaggedFeedback();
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

  // Wraps fetch() with the workspace's session token, and logs out automatically
  // if the token has expired or the server rejects it.
  const authFetch = async (url, options = {}) => {
    const headers = { ...(options.headers || {}) };
    if (authToken) headers['Authorization'] = `Bearer ${authToken}`;
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401) {
      logout();
      throw new Error('Session expired — please log in again');
    }
    return res;
  };

  // ─────────────────────────────────────────────────────────────────────────
  // AUTH
  // ─────────────────────────────────────────────────────────────────────────
  const fetchWorkspaceList = async () => {
    try {
      const res = await fetch(`${API_URL}/users`);
      const data = await res.json();
      if (Array.isArray(data)) setUsers(data);
    } catch (err) {
      console.error('Failed to load workspace list', err);
    }
  };

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    setAuthError('');
    if (!authName.trim() || !authPassword) {
      setAuthError('Enter a workspace name and password.');
      return;
    }
    if (authMode === 'signup' && authPassword !== authConfirmPassword) {
      setAuthError('Passwords do not match.');
      return;
    }
    setAuthLoading(true);
    try {
      if (authMode === 'signup') {
        const color = AVATAR_COLORS[users.length % AVATAR_COLORS.length];
        const res = await fetch(`${API_URL}/users`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: authName.trim(), password: authPassword, avatar_color: color })
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || 'Could not create workspace.');
        }
      }
      const loginRes = await fetch(`${API_URL}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: authName.trim(), password: authPassword })
      });
      if (!loginRes.ok) {
        const err = await loginRes.json().catch(() => ({}));
        throw new Error(err.detail || 'Login failed.');
      }
      const { token, user } = await loginRes.json();
      setAuthToken(token);
      setActiveUser(user);
      try { sessionStorage.setItem('docassist_session', JSON.stringify({ token, user })); } catch { /* private browsing, etc. */ }
      setAuthName('');
      setAuthPassword('');
      setAuthConfirmPassword('');
    } catch (err) {
      setAuthError(err.message || 'Something went wrong.');
    } finally {
      setAuthLoading(false);
    }
  };

  const logout = () => {
    setAuthToken(null);
    setActiveUser(null);
    setActiveSession(null);
    setChatMessages([]);
    setChatSessions([]);
    setDocuments([]);
    setSelectedMessageSources(null);
    setUserDropdownOpen(false);
    try { sessionStorage.removeItem('docassist_session'); } catch { /* ignore */ }
    fetchWorkspaceList();
  };

  // ─────────────────────────────────────────────────────────────────────────
  // CHAT SESSIONS
  // ─────────────────────────────────────────────────────────────────────────
  const fetchChatSessions = async () => {
    if (!activeUser) return;
    try {
      const res = await authFetch(`${API_URL}/users/${activeUser.id}/chats`);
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
      const res = await authFetch(`${API_URL}/users/${activeUser.id}/chats`, {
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
      await authFetch(`${API_URL}/users/${activeUser.id}/chats/${sessionId}`, { method: 'DELETE' });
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
      const res = await authFetch(`${API_URL}/users/${activeUser.id}/chats/${sessionId}/messages`);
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
  const sendMessage = async (e, directQuery = null, extraBody = {}) => {
    if (e) e?.preventDefault();
    const query = directQuery !== null ? directQuery : chatInput;
    if (!query.trim() || !activeUser) return;

    // Ensure we have an active session
    let sessionId = activeSession?.id;
    if (!sessionId) {
      try {
        const res = await authFetch(`${API_URL}/users/${activeUser.id}/chats`, {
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
    setPipelineStage('Sending query...');

    try {
      const res = await authFetch(`${API_URL}/chat/query/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query,
          user_id: activeUser.id,
          session_id: sessionId,
          ...extraBody,
        })
      });

      if (!res.ok || !res.body) throw new Error('Query failed');

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let data = null;
      let streamError = null;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let sepIndex;
        while ((sepIndex = buffer.indexOf('\n\n')) !== -1) {
          const rawEvent = buffer.slice(0, sepIndex);
          buffer = buffer.slice(sepIndex + 2);
          const line = rawEvent.split('\n').find(l => l.startsWith('data: '));
          if (!line) continue;
          const evt = JSON.parse(line.slice(6));
          if (evt.type === 'progress') {
            setPipelineStage(evt.label);
          } else if (evt.type === 'done') {
            data = evt.response;
          } else if (evt.type === 'error') {
            streamError = evt.message;
          }
        }
      }

      if (streamError || !data) throw new Error(streamError || 'Query failed');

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
        message_id: data.message_id,
        session_id: sessionId,
        feedback: null,
        // Agentic pipeline data:
        clarification: data.clarification,
        reasoning_chain: data.reasoning_chain,
        credibility_badges: data.credibility_badges,
        gap_detection: data.gap_detection,
        critique_report: data.critique_report,
        original_answer: data.original_answer,
        answer_diff: data.answer_diff,
        agent_logs: data.agent_logs,
        usage: data.usage,
        confidence_score: data.confidence_score,
        confidence_label: data.confidence_label,
        suggested_followups: data.suggested_followups,
        retrieved_chunks: data.retrieved_chunks,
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
      setPipelineStage(null);
    }
  };

  // ─────────────────────────────────────────────────────────────────────────
  // DOCUMENTS
  // ─────────────────────────────────────────────────────────────────────────
  const fetchDocuments = async () => {
    if (!activeUser) return;
    try {
      const res = await authFetch(`${API_URL}/documents`);
      const data = await res.json();
      if (Array.isArray(data)) setDocuments(data);
    } catch (err) { console.error(err); }
  };

  const fetchStats = async () => {
    if (!activeUser) return;
    try {
      const res = await authFetch(`${API_URL}/analytics/stats`);
      const data = await res.json();
      if (data?.total_documents !== undefined) setStats(data);
    } catch (err) { console.error(err); }
  };

  const fetchDupLogs = async () => {
    try {
      const res = await authFetch(`${API_URL}/duplicates/logs`);
      const data = await res.json();
      if (Array.isArray(data)) setDupLogs(data);
    } catch (err) { console.error(err); }
  };

  const fetchQueryAnalytics = async () => {
    if (!activeUser) return;
    try {
      const res = await authFetch(`${API_URL}/analytics/query-stats?days=30`);
      const data = await res.json();
      if (data && Array.isArray(data.daily_series)) setQueryAnalytics(data);
    } catch (err) { console.error(err); }
  };

  const fetchFlaggedFeedback = async () => {
    if (!activeUser) return;
    try {
      const res = await authFetch(`${API_URL}/users/${activeUser.id}/feedback/flagged`);
      const data = await res.json();
      if (Array.isArray(data)) setFlaggedFeedback(data);
    } catch (err) { console.error(err); }
  };

  // ── Feedback: thumbs up/down, invalidates the semantic cache on a downvote ──
  const submitFeedback = async (msg, rating) => {
    if (!activeUser || !msg.message_id || !msg.session_id) return;
    // Optimistic UI update; toggling the same rating again clears it
    const nextRating = msg.feedback === rating ? null : rating;
    setChatMessages(prev => prev.map(m => m.id === msg.id ? { ...m, feedback: nextRating } : m));
    if (!nextRating) return; // clearing feedback locally only — no "un-rate" endpoint needed yet
    try {
      await authFetch(`${API_URL}/users/${activeUser.id}/chats/${msg.session_id}/messages/${msg.message_id}/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rating: nextRating }),
      });
      if (nextRating === 'down') {
        showAlert('Thanks — marked for review and cleared from the answer cache.');
        fetchFlaggedFeedback();
      }
    } catch (err) {
      showAlert('Could not save feedback', 'error');
    }
  };

  // ── Opt-in gap-filling: resend the original query, approving specific sources ──
  const confirmGapFill = (originalQuery, sources) => {
    sendMessage(null, originalQuery, { confirmed_gap_sources: sources });
  };

  // ── Polling helper for async ingestion ────────────────────────────────────
  const pollIngestionStatus = (docId, docTitle) => {
    const interval = setInterval(async () => {
      try {
        const res = await authFetch(`${API_URL}/documents/${docId}/status`);
        if (!res.ok) { clearInterval(interval); return; }
        const data = await res.json();
        if (data.ingestion_status === 'COMPLETED') {
          clearInterval(interval);
          showAlert(`✅ '${docTitle}' processed successfully!`);
          fetchDocuments();
          fetchStats();
        } else if (data.ingestion_status === 'FAILED') {
          clearInterval(interval);
          showAlert(`❌ '${docTitle}' ingestion failed: ${data.ingestion_error || 'Unknown error'}`, 'error');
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
      const res = await authFetch(`${API_URL}/documents/upload`, { method: 'POST', body: formData });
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
      const res = await authFetch(`${API_URL}/documents/url`, { method: 'POST', body: formData });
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
      const res = await authFetch(`${API_URL}/documents/${id}`, { method: 'DELETE' });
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

  // ── Message actions: copy / regenerate / edit-and-resend ───────────────────
  const copyMessage = async (text, msgId) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(msgId);
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      showAlert('Could not copy to clipboard', 'error');
    }
  };

  const regenerateFrom = (userQuery) => {
    if (chatLoading) return;
    sendMessage(null, userQuery);
  };

  const editAndResend = (userQuery) => {
    setChatInput(userQuery);
    chatInputRef.current?.focus();
  };

  // Finds the user query that immediately precedes a given assistant message index
  const findPrecedingUserQuery = (index) => {
    for (let i = index - 1; i >= 0; i--) {
      if (chatMessages[i].role === 'user') return chatMessages[i].content;
    }
    return null;
  };

  // ── Visual source grounding: jump from a citation excerpt to its full source chunk ──
  const findFullChunkForCitation = (msg, citation) => {
    const chunks = msg.retrieved_chunks || [];
    const sameDoc = chunks.filter(c => c.document_id === citation.document_id);
    if (sameDoc.length === 0) return null;
    // Prefer the chunk whose full text actually contains the cited excerpt
    const exact = sameDoc.find(c => citation.supporting_excerpt && c.content.includes(citation.supporting_excerpt));
    return exact || sameDoc[0];
  };

  // ─────────────────────────────────────────────────────────────────────────
  // RENDER
  // ─────────────────────────────────────────────────────────────────────────
  if (!activeUser || !authToken) {
    return (
      <LoginScreen
        authMode={authMode} setAuthMode={setAuthMode}
        authName={authName} setAuthName={setAuthName}
        authPassword={authPassword} setAuthPassword={setAuthPassword}
        authConfirmPassword={authConfirmPassword} setAuthConfirmPassword={setAuthConfirmPassword}
        authError={authError} setAuthError={setAuthError}
        authLoading={authLoading}
        handleAuthSubmit={handleAuthSubmit}
        users={users}
        alert={alert}
      />
    );
  }

  return (
    <div className="app-shell">
      <Sidebar
        activeUser={activeUser}
        userDropdownOpen={userDropdownOpen} setUserDropdownOpen={setUserDropdownOpen}
        logout={logout}
        createNewChat={createNewChat}
        activeTab={activeTab} setActiveTab={setActiveTab}
        chatSessions={chatSessions}
        activeSession={activeSession} setActiveSession={setActiveSession}
        setSelectedMessageSources={setSelectedMessageSources}
        deleteSession={deleteSession}
      />

      {/* ─── MAIN CONTENT AREA ─── */}
      <main className="main-content">

        {/* ════════════════════════════════════════════════════════════ CHAT TAB */}
        {activeTab === 'chat' && (
          <div style={{ display: 'flex', flex: 1, height: '100%', overflow: 'hidden' }}>
            <ChatPanel
              activeUser={activeUser}
              chatMessages={chatMessages}
              chatLoading={chatLoading}
              pipelineStage={pipelineStage}
              chatInput={chatInput} setChatInput={setChatInput}
              chatInputRef={chatInputRef}
              chatEndRef={chatEndRef}
              sendMessage={sendMessage}
              handleSuggestionClick={handleSuggestionClick}
              copiedId={copiedId} copyMessage={copyMessage}
              findPrecedingUserQuery={findPrecedingUserQuery}
              regenerateFrom={regenerateFrom}
              editAndResend={editAndResend}
              expandedReasoning={expandedReasoning} setExpandedReasoning={setExpandedReasoning}
              expandedCritique={expandedCritique} setExpandedCritique={setExpandedCritique}
              selectedMessageSources={selectedMessageSources} setSelectedMessageSources={setSelectedMessageSources}
              submitFeedback={submitFeedback}
              confirmGapFill={confirmGapFill}
            />
            <SourcesPanel
              activeRightTab={activeRightTab} setActiveRightTab={setActiveRightTab}
              selectedMessageSources={selectedMessageSources}
              expandedCitation={expandedCitation} setExpandedCitation={setExpandedCitation}
              findFullChunkForCitation={findFullChunkForCitation}
              documents={documents}
            />
          </div>
        )}

        {/* ════════════════════════════════════════════════════════════ INGEST TAB */}
        {activeTab === 'ingest' && (
          <IngestPanel
            activeUser={activeUser}
            uploadType={uploadType} setUploadType={setUploadType}
            uploadTitle={uploadTitle} setUploadTitle={setUploadTitle}
            setUploadFile={setUploadFile}
            handleFileUpload={handleFileUpload}
            ingestLoading={ingestLoading}
            urlType={urlType} setUrlType={setUrlType}
            urlTitle={urlTitle} setUrlTitle={setUrlTitle}
            urlInput={urlInput} setUrlInput={setUrlInput}
            handleUrlSubmit={handleUrlSubmit}
            documents={documents}
            deleteConfirmId={deleteConfirmId} setDeleteConfirmId={setDeleteConfirmId}
            handleDeleteDoc={handleDeleteDoc}
          />
        )}

        {/* ════════════════════════════════════════════════════════════ DASHBOARD TAB */}
        {activeTab === 'dashboard' && (
          <DashboardPanel
            stats={stats}
            users={users}
            activeUser={activeUser}
            queryAnalytics={queryAnalytics}
            flaggedFeedback={flaggedFeedback}
          />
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
