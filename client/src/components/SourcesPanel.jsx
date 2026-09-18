export default function SourcesPanel({
  activeRightTab, setActiveRightTab,
  selectedMessageSources,
  expandedCitation, setExpandedCitation,
  findFullChunkForCitation,
  documents,
}) {
  return (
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
                  <div className="citation-label">Supporting Excerpts — click to view full source context</div>
                  {selectedMessageSources.citations.map((cit, i) => {
                    const citKey = `${selectedMessageSources.id}-${i}`;
                    const isOpen = expandedCitation === citKey;
                    const fullChunk = isOpen ? findFullChunkForCitation(selectedMessageSources, cit) : null;
                    return (
                      <div
                        key={i}
                        className={`citation-item citation-item-clickable ${isOpen ? 'open' : ''}`}
                        onClick={() => setExpandedCitation(isOpen ? null : citKey)}
                      >
                        <div className="citation-doc">
                          ↳ {cit.document_title}
                          {cit.page_number && <span className="citation-loc"> · p.{cit.page_number}</span>}
                          {cit.timestamp && <span className="citation-loc"> · {cit.timestamp}</span>}
                          <span className="citation-expand-hint">{isOpen ? '▲ hide source' : '▼ view source'}</span>
                        </div>
                        <div className="citation-text">"{cit.supporting_excerpt}"</div>
                        {isOpen && (
                          <div className="citation-full-context">
                            {fullChunk ? fullChunk.content : 'Full source chunk unavailable for this citation.'}
                          </div>
                        )}
                      </div>
                    );
                  })}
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
              {selectedMessageSources.usage && (
                <div className="usage-panel">
                  <div className="usage-panel-row">
                    <span className="usage-stat">
                      <span className="usage-stat-value">{(selectedMessageSources.usage.total_duration_ms / 1000).toFixed(1)}s</span>
                      <span className="usage-stat-label">Total latency</span>
                    </span>
                    <span className="usage-stat">
                      <span className="usage-stat-value">{selectedMessageSources.usage.llm_call_count}</span>
                      <span className="usage-stat-label">LLM calls</span>
                    </span>
                    <span className="usage-stat">
                      <span className="usage-stat-value">{selectedMessageSources.usage.total_tokens.toLocaleString()}</span>
                      <span className="usage-stat-label">Tokens</span>
                    </span>
                    <span className="usage-stat">
                      <span className="usage-stat-value">~${selectedMessageSources.usage.estimated_cost_usd.toFixed(4)}</span>
                      <span className="usage-stat-label">Est. cost</span>
                    </span>
                  </div>
                  <div className="usage-panel-note">Cost is a rough estimate from published flash-tier list prices, not exact billing.</div>
                </div>
              )}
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
        <div className="panel-kb-label">Grounded Corpus Size</div>
        <div className="panel-kb-count">
          {documents.filter(d => !d.is_duplicate).length} Document{documents.filter(d => !d.is_duplicate).length !== 1 ? 's' : ''}
        </div>
      </div>
    </aside>
  );
}
