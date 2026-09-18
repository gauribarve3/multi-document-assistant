import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

export default function ChatPanel({
  activeUser,
  chatMessages,
  chatLoading,
  pipelineStage,
  chatInput, setChatInput,
  chatInputRef,
  chatEndRef,
  sendMessage,
  handleSuggestionClick,
  copiedId, copyMessage,
  findPrecedingUserQuery,
  regenerateFrom,
  editAndResend,
  expandedReasoning, setExpandedReasoning,
  expandedCritique, setExpandedCritique,
  selectedMessageSources, setSelectedMessageSources,
  submitFeedback,
  confirmGapFill,
}) {
  return (
    <div className="chat-area" style={{ flex: 1 }}>

      {/* Messages Container */}
      <div className="messages-container">
        {chatMessages.length === 0 ? (
          <div className="chat-hero">
            <div className="chat-hero-orb">💠</div>
            <div className="chat-hero-greeting">Hello, {activeUser ? activeUser.name : 'there'}</div>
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
          chatMessages.map((msg, msgIdx) => (
            <div key={msg.id} className={`message-row ${msg.role === 'user' ? 'user' : ''}`}>
              <div className="message-avatar">
                {msg.role === 'user' ? (
                  activeUser ? activeUser.name[0].toUpperCase() : 'U'
                ) : '🤖'}
              </div>
              <div className="message-body">
                <div className={`bubble ${msg.role === 'user' ? 'user' : msg.is_error ? 'error' : 'assistant'}`}>
                  {msg.role === 'assistant' ? (
                    <div className="markdown-body">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                    </div>
                  ) : msg.content}
                  {msg.from_cache && (
                    <span className="cache-badge" title="Served from semantic cache">⚡ Cached</span>
                  )}
                </div>

                {/* Message actions: copy / regenerate (assistant), edit & resend (user) */}
                {msg.role === 'assistant' && !msg.is_error && (
                  <div className="msg-actions">
                    <button className="msg-action-btn" onClick={() => copyMessage(msg.content, msg.id)} title="Copy response">
                      {copiedId === msg.id ? '✓ Copied' : '⧉ Copy'}
                    </button>
                    {!msg.clarification?.is_ambiguous && (
                      <button
                        className="msg-action-btn"
                        onClick={() => {
                          const q = findPrecedingUserQuery(msgIdx);
                          if (q) regenerateFrom(q);
                        }}
                        disabled={chatLoading}
                        title="Regenerate this response"
                      >
                        ↻ Regenerate
                      </button>
                    )}
                    {msg.message_id && (
                      <>
                        <button
                          className={`msg-action-btn feedback-btn ${msg.feedback === 'up' ? 'active-up' : ''}`}
                          onClick={() => submitFeedback(msg, 'up')}
                          title="Good answer"
                        >
                          👍
                        </button>
                        <button
                          className={`msg-action-btn feedback-btn ${msg.feedback === 'down' ? 'active-down' : ''}`}
                          onClick={() => submitFeedback(msg, 'down')}
                          title="Bad answer — flags for review and clears the cache"
                        >
                          👎
                        </button>
                      </>
                    )}
                  </div>
                )}
                {msg.role === 'user' && (
                  <div className="msg-actions">
                    <button className="msg-action-btn" onClick={() => editAndResend(msg.content)} title="Edit and resend">
                      ✎ Edit &amp; resend
                    </button>
                  </div>
                )}

                {/* Inline agentic signal chips — visible without any click */}
                {msg.role === 'assistant' && !msg.is_error && (msg.confidence_label || msg.credibility_badges || msg.critique_report?.self_corrected) && (
                  <div className="inline-signal-row">
                    {msg.confidence_label && (
                      <span
                        className={`inline-chip confidence-${msg.confidence_label.toLowerCase()}`}
                        title={`Blends retrieval match, source credibility, and critique faithfulness into one score`}
                      >
                        {msg.confidence_label === 'High' ? '●' : msg.confidence_label === 'Medium' ? '◐' : '○'} {msg.confidence_label} confidence ({msg.confidence_score}%)
                      </span>
                    )}
                    {msg.credibility_badges && Object.values(msg.credibility_badges).slice(0, 3).map((badge, i) => (
                      <span key={i} className={`credibility-badge inline ${badge.tier.toLowerCase().replace('+', '-plus')}`} title={`Credibility Score: ${badge.score}`}>
                        {badge.tier}
                      </span>
                    ))}
                    {msg.critique_report?.self_corrected && (
                      <span className="inline-chip self-corrected" title="The critique agent found and corrected an unsupported claim in the original draft">
                        🛡️ Self-corrected
                      </span>
                    )}
                  </div>
                )}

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

                {/* Gap Detection: found sources, awaiting user approval to ingest */}
                {msg.role === 'assistant' && msg.gap_detection?.needs_confirmation && (
                  <div className="gap-confirm-card">
                    <div className="gap-alert-header">
                      🌐 Local corpus didn't cover this — found external sources
                    </div>
                    <div className="gap-alert-detail">
                      {msg.gap_detection.reason}. Want DocAssist to ingest these into your workspace and try again?
                    </div>
                    <div className="gap-confirm-list">
                      {msg.gap_detection.discovered_sources.map((s, idx) => (
                        <div key={idx} className="gap-confirm-source">
                          <span className="gap-source-tag">🔗 {s.title}</span>
                          <span className="gap-source-url">{s.url}</span>
                        </div>
                      ))}
                    </div>
                    <div className="gap-confirm-actions">
                      <button
                        className="btn-primary"
                        style={{ padding: '8px 16px', fontSize: 12 }}
                        onClick={() => {
                          const q = findPrecedingUserQuery(msgIdx);
                          confirmGapFill(q, msg.gap_detection.discovered_sources);
                        }}
                        disabled={chatLoading}
                      >
                        Yes, ingest & answer
                      </button>
                      <span className="gap-confirm-skip-hint">or just ignore this to skip</span>
                    </div>
                  </div>
                )}

                {/* Gap Detection: sources were ingested after user confirmation */}
                {msg.role === 'assistant' && msg.gap_detection?.ingested_count > 0 && (
                  <div className="gap-ingest-alert">
                    <div className="gap-alert-header">
                      ✅ Ingested {msg.gap_detection.ingested_count} approved source{msg.gap_detection.ingested_count > 1 ? 's' : ''}
                    </div>
                    <div className="gap-alert-sources">
                      {msg.gap_detection.discovered_sources.filter(s => s.was_ingested).map((s, idx) => (
                        <span key={idx} className="gap-source-tag">📥 {s.title}</span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Gap Detection: gap found, no external sources available at all */}
                {msg.role === 'assistant' && msg.gap_detection?.gap_detected && !msg.gap_detection.needs_confirmation && !msg.gap_detection.ingested_count && (
                  <div className="gap-ingest-alert" style={{ background: 'rgba(239, 68, 68, 0.05)', borderColor: 'rgba(239, 68, 68, 0.2)' }}>
                    <div className="gap-alert-header" style={{ color: '#f87171' }}>
                      ⚠️ Knowledge Gap Detected
                    </div>
                    <div className="gap-alert-detail">
                      Corpus insufficient: {msg.gap_detection.reason}. No relevant external sources were found either.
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

                {/* Follow-up question suggestions */}
                {msg.role === 'assistant' && msg.suggested_followups && msg.suggested_followups.length > 0 && (
                  <div className="followup-row">
                    {msg.suggested_followups.map((fq, i) => (
                      <button key={i} className="followup-chip" onClick={() => sendMessage(null, fq)} disabled={chatLoading}>
                        {fq} →
                      </button>
                    ))}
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
                <div className="pipeline-progress-row">
                  <div className="typing-indicator">
                    <div className="typing-dot" />
                    <div className="typing-dot" />
                    <div className="typing-dot" />
                  </div>
                  {pipelineStage && <span className="pipeline-stage-text">{pipelineStage}</span>}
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
            ref={chatInputRef}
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
  );
}
