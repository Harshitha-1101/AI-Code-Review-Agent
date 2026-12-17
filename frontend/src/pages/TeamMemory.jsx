import React, { useEffect, useState } from "react";
import { BrainIcon } from "../components/Icons";
import { SeverityBadge } from "../components/SeverityBadge";
import { api } from "../services/api";

export default function TeamMemory({ teamId }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [reflecting, setReflecting] = useState(false);
  const [reflection, setReflection] = useState(null);
  const [error, setError] = useState(null);

  const [newRule, setNewRule] = useState("");
  const [savingRule, setSavingRule] = useState(false);
  const [ruleFeedback, setRuleFeedback] = useState(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getMemory(teamId, false);
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setReflection(null);
    load();
  }, [teamId]);

  const handleReflect = async () => {
    setReflecting(true);
    try {
      const res = await api.reflectMemory(teamId);
      setReflection(res);
    } catch (err) {
      setReflection({ status: "error", error: err.message });
    } finally {
      setReflecting(false);
    }
  };

  const handleQuickRule = async (e) => {
    e.preventDefault();
    if (!newRule.trim()) return;
    setSavingRule(true);
    setRuleFeedback(null);
    try {
      const created = await api.addMemoryRule({
        rule_text: newRule.trim(),
        team_id: teamId,
      });
      setNewRule("");
      setRuleFeedback(
        created.retained_in_hindsight
          ? "Rule saved and retained in Hindsight memory."
          : `Saved locally; Hindsight retention failed: ${created.retention_error}`
      );
      await load();
    } catch (err) {
      setRuleFeedback(err.message);
    } finally {
      setSavingRule(false);
    }
  };

  if (loading) return <div className="card">Loading Hindsight Team Memory...</div>;
  if (error) return <div className="alert alert-danger">{error}</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Team Memory (Hindsight)</h1>
          <p className="page-subtitle">
            Persistent memory bank <span className="mono">{data.bank_id}</span> for team{" "}
            <span className="mono">{data.team_id}</span>. Never simulated — displays live Hindsight & SQLite records.
          </p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn" onClick={load}>
            Refresh
          </button>
          <button
            type="button"
            className="btn btn-memory"
            onClick={handleReflect}
            disabled={reflecting}
          >
            <BrainIcon size={15} />
            {reflecting ? "Reflecting..." : "Run Hindsight Reflect"}
          </button>
        </div>
      </div>

      {data.hindsight_status !== "connected" && (
        <div className="alert alert-warning">
          <strong>Hindsight Status ({data.hindsight_status}):</strong>{" "}
          {data.hindsight_error || "Configure HINDSIGHT_API_KEY to enable live Hindsight persistence."}
        </div>
      )}

      {reflection && (
        <div
          className={`alert ${reflection.status === "completed" ? "alert-memory" : "alert-warning"}`}
        >
          <strong>Hindsight Reflect Synthesis:</strong>
          <div style={{ marginTop: 6, whiteSpace: "pre-wrap" }}>
            {reflection.summary || reflection.error}
          </div>
        </div>
      )}

      {/* Retain New Rule Directly */}
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-header">
          <h2 className="card-title">Retain Rule Directly to Hindsight</h2>
        </div>
        <form onSubmit={handleQuickRule} style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <input
            type="text"
            className="input"
            style={{ flex: 1, minWidth: 260 }}
            placeholder='e.g. "Always use parameterized SQL queries; never concatenate user input into SQL."'
            value={newRule}
            onChange={(e) => setNewRule(e.target.value)}
            disabled={savingRule}
          />
          <button type="submit" className="btn btn-memory" disabled={savingRule}>
            {savingRule ? "Retaining..." : "Retain Rule"}
          </button>
        </form>
        {ruleFeedback && (
          <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--text-secondary)" }}>
            {ruleFeedback}
          </div>
        )}
      </div>

      <div className="grid-2" style={{ marginBottom: 18 }}>
        {/* Remembered Hindsight Memories */}
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">
              <BrainIcon size={16} />
              Hindsight Bank Memories ({data.total_memories})
            </h2>
          </div>
          {data.memories.length === 0 ? (
            <div className="empty-state">
              {data.hindsight_status === "connected"
                ? "No memories stored in this Hindsight bank yet."
                : "Unavailable while Hindsight is disconnected."}
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10, maxHeight: 460, overflowY: "auto" }}>
              {data.memories.map((mem, idx) => (
                <div
                  key={mem.id || idx}
                  style={{
                    padding: "12px 14px",
                    borderRadius: 8,
                    border: "1px solid var(--memory-border)",
                    background: "var(--bg-app)",
                  }}
                >
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 6 }}>
                    {mem.fact_type && <span className="badge badge-memory">{mem.fact_type}</span>}
                    {mem.context && <span className="badge badge-neutral">{mem.context}</span>}
                    {mem.created_at && (
                      <span className="muted" style={{ fontSize: 11, marginLeft: "auto" }}>
                        {mem.created_at}
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: 13, lineHeight: 1.5 }}>{mem.text}</div>
                  {mem.tags?.length > 0 && (
                    <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginTop: 8 }}>
                      {mem.tags.map((t, ti) => (
                        <span key={ti} className="badge badge-neutral" style={{ fontSize: 10.5 }}>
                          {t}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Learned Rules & Recurring Issues */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Learned & Active Rules ({data.learned_rules.length})</h2>
            </div>
            {data.learned_rules.length === 0 ? (
              <div className="empty-state">No active team rules yet.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {data.learned_rules.map((rule) => (
                  <div
                    key={rule.id}
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      border: "1px solid var(--border)",
                      background: "var(--bg-app)",
                    }}
                  >
                    <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap", marginBottom: 4 }}>
                      <SeverityBadge severity={rule.severity} />
                      <span className="badge badge-neutral">{rule.source}</span>
                      <span className="badge badge-neutral">{rule.scope}</span>
                    </div>
                    <div style={{ fontWeight: 600, fontSize: 13 }}>{rule.title}</div>
                    <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
                      {rule.rule_text}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Recurring Mistakes</h2>
            </div>
            {data.recurring_issues.length === 0 ? (
              <div className="empty-state">No recurring patterns recorded yet.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {data.recurring_issues.map((issue, idx) => (
                  <div
                    key={idx}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      padding: "9px 12px",
                      borderRadius: 8,
                      border: "1px solid var(--border)",
                      background: "var(--bg-app)",
                    }}
                  >
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600 }}>{issue.title}</div>
                      <span className="muted" style={{ fontSize: 11.5 }}>{issue.category}</span>
                    </div>
                    <span className="badge badge-neutral">{issue.occurrences}x</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Solved Cases & Best Solution Methods */}
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-header">
          <h2 className="card-title">
            Solved Cases & Best Solution Methods ({data.solved_solutions?.length || 0})
          </h2>
          <span className="badge badge-success">Ranked by Effectiveness</span>
        </div>
        {!data.solved_solutions?.length ? (
          <div className="empty-state">
            Accept review recommendations or re-submit fixed code for a file to automatically record solved problems and winning solution methods.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Winning Method</th>
                  <th>Problem Solved & Summary</th>
                  <th>Track Record</th>
                  <th>Effectiveness</th>
                  <th>Hindsight</th>
                </tr>
              </thead>
              <tbody>
                {data.solved_solutions.map((sol) => (
                  <tr key={sol.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{sol.solution_method}</div>
                      <span className="badge badge-neutral" style={{ marginTop: 4 }}>{sol.category}</span>
                    </td>
                    <td style={{ maxWidth: 420 }}>
                      <div style={{ fontWeight: 600, fontSize: 13 }}>{sol.problem_title}</div>
                      <div style={{ color: "var(--text-secondary)", fontSize: 12.5, marginTop: 4 }}>
                        {sol.solution_summary.slice(0, 180)}
                        {sol.solution_summary.length > 180 ? "..." : ""}
                      </div>
                      {sol.fixed_code_excerpt && (
                        <pre className="code-block" style={{ marginTop: 6, fontSize: 11.5 }}>
                          {sol.fixed_code_excerpt.slice(0, 240)}
                        </pre>
                      )}
                    </td>
                    <td className="muted" style={{ fontSize: 12 }}>
                      <div>+{sol.times_accepted} accepted</div>
                      <div>{sol.times_verified_solved} verified fixed</div>
                      <div>-{sol.times_rejected} rejected</div>
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          sol.effectiveness_score >= 70
                            ? "badge-success"
                            : sol.effectiveness_score >= 40
                              ? "badge-medium"
                              : "badge-critical"
                        }`}
                      >
                        {sol.effectiveness_score}%
                      </span>
                    </td>
                    <td>
                      {sol.retained_in_hindsight ? (
                        <span className="badge badge-memory">Retained</span>
                      ) : (
                        <span className="badge badge-neutral">Local</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Feedback History */}
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Feedback History (Accepted & Rejected Suggestions)</h2>
        </div>
        {data.feedback_history.length === 0 ? (
          <div className="empty-state">No developer feedback recorded yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Decision</th>
                  <th>Finding & File</th>
                  <th>Scope & Reason</th>
                  <th>Hindsight Sync</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {data.feedback_history.map((fb) => (
                  <tr key={fb.id}>
                    <td>
                      <span
                        className={`badge ${
                          fb.decision === "accepted" ? "badge-success" : "badge-critical"
                        }`}
                      >
                        {fb.decision}
                      </span>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{fb.finding_title}</div>
                      <div className="mono muted" style={{ fontSize: 11.5 }}>{fb.file_name}</div>
                    </td>
                    <td>
                      <span className="badge badge-neutral">{fb.scope}</span>
                      {fb.reason && (
                        <div style={{ marginTop: 4, color: "var(--text-secondary)", fontSize: 12.5 }}>
                          {fb.reason}
                        </div>
                      )}
                    </td>
                    <td>
                      {fb.retained_in_hindsight ? (
                        <span className="badge badge-memory">Retained</span>
                      ) : (
                        <span className="badge badge-neutral">
                          {fb.retention_error ? "Failed" : "Local Only"}
                        </span>
                      )}
                    </td>
                    <td className="muted" style={{ fontSize: 12 }}>
                      {new Date(fb.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
