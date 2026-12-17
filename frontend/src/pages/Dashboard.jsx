import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { BrainIcon, ShieldIcon } from "../components/Icons";
import { SeverityBadge } from "../components/SeverityBadge";

export default function Dashboard({ teamId, onNavigate, onOpenReview }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getDashboard(teamId);
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [teamId]);

  if (loading) {
    return <div className="card">Loading dashboard metrics...</div>;
  }

  if (error) {
    return <div className="alert alert-danger">Failed to load dashboard: {error}</div>;
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Engineering Quality Dashboard</h1>
          <p className="page-subtitle">
            Live analytics from SQLite and Hindsight bank <span className="mono">{data.bank_id}</span>.
          </p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn" onClick={load}>
            Refresh
          </button>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate("new-review")}>
            New Code Review
          </button>
        </div>
      </div>

      {!data.system_health?.groq_configured && (
        <div className="alert alert-warning">
          <strong>GROQ_API_KEY missing:</strong> Add your Groq API key in <span className="mono">.env</span>{" "}
          to execute live LLM reviews.
        </div>
      )}

      {data.system_health?.hindsight?.status !== "connected" && (
        <div className="alert alert-warning">
          <strong>Hindsight Memory ({data.system_health?.hindsight?.status}):</strong>{" "}
          {data.system_health?.hindsight?.error || "Configure HINDSIGHT_API_KEY to persist team memory."}
        </div>
      )}

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-label">Total Code Reviews</div>
          <div className="stat-value">{data.total_reviews}</div>
          <div className="stat-foot">{data.memory_influenced_reviews} memory-enhanced</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Critical Issues</div>
          <div className="stat-value" style={{ color: "#fca5a5" }}>
            {data.critical_issues}
          </div>
          <div className="stat-foot">Highest-risk findings</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Security Issues</div>
          <div className="stat-value" style={{ color: "#fdba74" }}>
            {data.security_issues}
          </div>
          <div className="stat-foot">Static + AI security checks</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Suggestions Accepted</div>
          <div className="stat-value" style={{ color: "#6ee7b7" }}>
            {data.suggestions_accepted}
          </div>
          <div className="stat-foot">Retained as team knowledge</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Suggestions Rejected</div>
          <div className="stat-value" style={{ color: "#cbd5e1" }}>
            {data.suggestions_rejected}
          </div>
          <div className="stat-foot">Captured with context</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Learned Standards</div>
          <div className="stat-value" style={{ color: "#c4b5fd" }}>
            {data.learned_standards_count}
          </div>
          <div className="stat-foot">Active team rules</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Solved Cases & Methods</div>
          <div className="stat-value" style={{ color: "#38bdf8" }}>
            {data.solved_cases_count}
          </div>
          <div className="stat-foot">{data.verified_fixes_count} verified fix(es)</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Recent Review Activity</h2>
            <button type="button" className="btn btn-sm" onClick={() => onNavigate("history")}>
              View All
            </button>
          </div>
          {data.recent_reviews.length === 0 ? (
            <div className="empty-state">
              <p style={{ marginTop: 0 }}>No reviews yet for team <span className="mono">{data.team_id}</span>.</p>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => onNavigate("new-review")}>
                Submit First Review
              </button>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>File</th>
                    <th>Findings</th>
                    <th>Memory</th>
                    <th>Feedback</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_reviews.map((rev) => (
                    <tr
                      key={rev.id}
                      className="clickable"
                      onClick={() => onOpenReview(rev.id)}
                    >
                      <td>
                        <div className="mono" style={{ fontWeight: 600 }}>{rev.file_name}</div>
                        <div className="muted" style={{ fontSize: 11.5 }}>
                          {new Date(rev.created_at).toLocaleString()}
                        </div>
                      </td>
                      <td>
                        {rev.finding_count} total
                        {rev.critical_count > 0 && (
                          <span className="badge badge-critical" style={{ marginLeft: 6 }}>
                            {rev.critical_count} crit
                          </span>
                        )}
                      </td>
                      <td>
                        {rev.memory_used ? (
                          <span className="badge badge-memory">Recalled</span>
                        ) : (
                          <span className="badge badge-neutral">{rev.memory_status}</span>
                        )}
                      </td>
                      <td className="muted" style={{ fontSize: 12 }}>
                        +{rev.accepted_count} / -{rev.rejected_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title">
              <ShieldIcon size={16} />
              Recurring Issues
            </h2>
            <button type="button" className="btn btn-sm btn-memory" onClick={() => onNavigate("memory")}>
              <BrainIcon size={14} />
              Team Memory
            </button>
          </div>
          {data.recurring_issues.length === 0 ? (
            <div className="empty-state">
              Recurring patterns appear here once multiple reviews accumulate.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {data.recurring_issues.map((issue, idx) => (
                <div
                  key={idx}
                  style={{
                    padding: "11px 13px",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: "var(--bg-app)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 10,
                  }}
                >
                  <div>
                    <div style={{ fontSize: 13.5, fontWeight: 600 }}>{issue.title}</div>
                    <div style={{ display: "flex", gap: 6, marginTop: 6, alignItems: "center" }}>
                      <SeverityBadge severity={issue.severity} />
                      <span className="badge badge-neutral">{issue.category}</span>
                    </div>
                  </div>
                  <div style={{ textAlign: "right", fontSize: 12 }}>
                    <div style={{ fontWeight: 700 }}>{issue.occurrences}x</div>
                    <div className="muted">
                      {issue.accepted_count} acc / {issue.rejected_count} rej
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {data.best_solution_methods?.length > 0 && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="card-header">
            <h2 className="card-title">Top Proven Solution Methods (Getting Smarter Over Time)</h2>
            <button type="button" className="btn btn-sm btn-memory" onClick={() => onNavigate("memory")}>
              Inspect All Solutions
            </button>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Winning Solution Method</th>
                  <th>Problem Solved</th>
                  <th>Category</th>
                  <th>Track Record</th>
                  <th>Effectiveness</th>
                </tr>
              </thead>
              <tbody>
                {data.best_solution_methods.map((sol) => (
                  <tr key={sol.id}>
                    <td style={{ fontWeight: 600 }}>{sol.solution_method}</td>
                    <td style={{ color: "var(--text-secondary)" }}>{sol.problem_title}</td>
                    <td>
                      <span className="badge badge-neutral">{sol.category}</span>
                    </td>
                    <td className="muted" style={{ fontSize: 12 }}>
                      {sol.times_accepted} accepted · {sol.times_verified_solved} verified solved · {sol.times_rejected} rejected
                    </td>
                    <td>
                      <span className="badge badge-success">{sol.effectiveness_score}%</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
