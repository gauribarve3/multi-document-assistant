import UserAvatar from './UserAvatar';
import { SOURCE_ICONS } from '../constants';

export default function IngestPanel({
  activeUser,
  uploadType, setUploadType,
  uploadTitle, setUploadTitle,
  setUploadFile,
  handleFileUpload,
  ingestLoading,
  urlType, setUrlType,
  urlTitle, setUrlTitle,
  urlInput, setUrlInput,
  handleUrlSubmit,
  documents,
  deleteConfirmId, setDeleteConfirmId,
  handleDeleteDoc,
}) {
  return (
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
  );
}
