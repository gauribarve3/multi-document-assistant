import UserAvatar from './UserAvatar';
import { SOURCE_ICONS } from '../constants';

export default function DashboardPanel({ stats, users, activeUser, queryAnalytics, flaggedFeedback }) {
  const maxDailyCount = queryAnalytics?.daily_series?.length
    ? Math.max(...queryAnalytics.daily_series.map(d => d.query_count))
    : 0;
  const maxTopicCount = queryAnalytics?.top_topics?.length
    ? Math.max(...queryAnalytics.top_topics.map(t => t.count))
    : 0;

  return (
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

      {/* Query analytics */}
      {queryAnalytics && (
        <div className="glass-card" style={{ marginBottom: 24 }}>
          <div className="card-title">Query Analytics — last {queryAnalytics.days} days</div>

          <div className="stats-grid" style={{ marginBottom: 18 }}>
            <div className="stat-card" style={{ padding: '14px 10px' }}>
              <div className="stat-value" style={{ fontSize: 22, color: 'var(--text-primary)' }}>{queryAnalytics.total_queries}</div>
              <div className="stat-label">Total Queries</div>
            </div>
            <div className="stat-card" style={{ padding: '14px 10px' }}>
              <div className="stat-value" style={{ fontSize: 22, color: 'var(--accent-soft)' }}>{queryAnalytics.overall_cache_hit_rate}%</div>
              <div className="stat-label">Cache Hit Rate</div>
            </div>
          </div>

          {queryAnalytics.daily_series.length > 0 ? (
            <>
              <div style={{ fontSize: 11, color: 'var(--text-muted)', fontWeight: 700, marginBottom: 8, textTransform: 'uppercase', letterSpacing: 1 }}>Daily Volume & Cache Hit Rate</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 18 }}>
                {queryAnalytics.daily_series.map(day => (
                  <div key={day.date} className="bar-chart-row">
                    <span className="bar-label">{day.date}</span>
                    <div className="bar-track">
                      <div className="bar-fill" style={{ width: `${maxDailyCount ? (day.query_count / maxDailyCount) * 100 : 0}%` }} />
                    </div>
                    <span className="bar-count">{day.query_count}q · {day.cache_hit_rate}% cached</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="empty-state" style={{ padding: '16px 0' }}>
              <div>No queries logged yet — ask something in Explore Chat to start building analytics.</div>
            </div>
          )}

          {queryAnalytics.top_topics.length > 0 && (
            <>
              <div style={{ fontSize: 11, color: 'var(--text-muted)', fontWeight: 700, marginBottom: 8, textTransform: 'uppercase', letterSpacing: 1 }}>Top Topics</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {queryAnalytics.top_topics.map(t => (
                  <span
                    key={t.word}
                    className="topic-tag"
                    style={{ opacity: 0.5 + 0.5 * (t.count / maxTopicCount) }}
                  >
                    {t.word} <span className="topic-tag-count">{t.count}</span>
                  </span>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* Needs-review queue (thumbs-down answers) */}
      {flaggedFeedback && flaggedFeedback.length > 0 && (
        <div className="glass-card" style={{ marginBottom: 24 }}>
          <div className="card-title">⚠️ Needs Review ({flaggedFeedback.length})</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {flaggedFeedback.map(item => (
              <div key={item.message_id} className="review-item">
                <div className="review-item-query">{item.query || '(unknown question)'}</div>
                <div className="review-item-answer">{item.answer}</div>
                <div className="review-item-meta">{item.session_title} · {new Date(item.created_at).toLocaleString()}</div>
              </div>
            ))}
          </div>
        </div>
      )}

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
  );
}
