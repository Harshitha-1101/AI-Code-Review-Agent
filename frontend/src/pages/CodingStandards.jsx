import React, { useEffect, useState } from "react";
import { SeverityBadge } from "../components/SeverityBadge";
import { api } from "../services/api";

export default function CodingStandards({ teamId }) {
  const [standards, setStandards] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [syncMessage, setSyncMessage] = useState(null);
  const [syncing, setSyncing] = useState(false);

  const [title, setTitle] = useState("");
  const [ruleText, setRuleText] = useState("");
  const [category, setCategory] = useState("Team Standards");
  const [severity, setSeverity] = useState("High");
  const [scope, setScope] = useState("team_standard");
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getStandards(teamId);
      setStandards(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [teamId]);

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!ruleText.trim()) return;
    setSaving(true);
    setError(null);
    try {
      await api.createStandard({
        title: title.trim(),
        rule_text: ruleText.trim(),
        category,
        severity,
        scope,
        team_id: teamId,
      });
      setTitle("");
      setRuleText("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleToggle = async (id) => {
    try {
      const updated = await api.toggleStandard(id);
      setStandards((prev) => prev.map((s) => (s.id === id ? updated : s)));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSyncInbuilt = async () => {
    setSyncing(true);
    setSyncMessage(null);
    try {
      const res = await api.syncInbuiltStandards(teamId);
      setSyncMessage(
        res.error
          ? `Synced ${res.synced} rule(s); error: ${res.error}`
          : `Synced ${res.synced} enabled inbuilt rule(s) to Hindsight memory.`
      );
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSyncing(false);
    }
  };

  const handleRemove = async (id) => {
    try {
      await api.deleteStandard(id);
      setStandards((prev) => prev.filter((s) => s.id !== id));
    } catch (err) {
      setError(err.message);
    }
  };

  const inbuiltStandards = standards.filter((s) => s.source === "inbuilt");
  const customStandards = standards.filter((s) => s.source !== "inbuilt" && s.active);
  const unsyncedInbuiltCount = inbuiltStandards.filter((s) => s.active && !s.retained_in_hindsight).length;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Team Coding Standards</h1>
          <p className="page-subtitle">
            Universal inbuilt rules apply across all programming languages out of the box. Add custom team rules below only when needed.
          </p>
        </div>
        <div className="header-actions">
          <button
            type="button"
            className="btn btn-memory"
            onClick={handleSyncInbuilt}
            disabled={syncing || unsyncedInbuiltCount === 0}
          >
            {syncing
              ? "Syncing to Hindsight..."
              : unsyncedInbuiltCount > 0
                ? `Sync ${unsyncedInbuiltCount} Inbuilt Rule(s) to Hindsight`
                : "Inbuilt Rules Synced"}
          </button>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}
      {syncMessage && <div className="alert alert-memory">{syncMessage}</div>}

      {/* Inbuilt Universal Coding Standards */}
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-header">
          <h2 className="card-title">
            Inbuilt Universal Standards (All Languages) — {inbuiltStandards.filter((s) => s.active).length}/{inbuiltStandards.length} Enabled
          </h2>
          <span className="badge badge-success">Ready Out-of-the-Box</span>
        </div>

        {loading ? (
          <div className="muted">Loading inbuilt standards...</div>
        ) : (
          <div className="grid-2">
            {inbuiltStandards.map((std) => (
              <div
                key={std.id}
                style={{
                  padding: "13px 14px",
                  borderRadius: 8,
                  border: "1px solid var(--border)",
                  background: "var(--bg-app)",
                  opacity: std.active ? 1 : 0.55,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                    <SeverityBadge severity={std.severity} />
                    <span className="badge badge-neutral">{std.category}</span>
                    <span className="badge badge-neutral">inbuilt</span>
                    {std.retained_in_hindsight && <span className="badge badge-memory">In Hindsight</span>}
                  </div>
                  <button
                    type="button"
                    className={`btn btn-sm ${std.active ? "btn-success" : ""}`}
                    onClick={() => handleToggle(std.id)}
                  >
                    {std.active ? "Enabled" : "Disabled"}
                  </button>
                </div>
                <div style={{ fontWeight: 600, fontSize: 13.5, marginTop: 8 }}>{std.title}</div>
                <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
                  {std.rule_text}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Add Custom Team Standard</h2>
          </div>
          <form onSubmit={handleAdd}>
            <div className="form-row">
              <label className="form-label">Rule Specification</label>
              <textarea
                className="textarea"
                value={ruleText}
                onChange={(e) => setRuleText(e.target.value)}
                placeholder="Type any custom team rule (title & metadata auto-default if left blank)..."
                required
              />
            </div>

            <div className="form-row">
              <label className="form-label">Standard Title (Optional — auto-generated if blank)</label>
              <input
                className="input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Enforce Structured Logging"
              />
            </div>

            <div className="grid-3">
              <div className="form-row">
                <label className="form-label">Category</label>
                <select className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="Team Standards">Team Standards</option>
                  <option value="Security">Security</option>
                  <option value="Bugs">Bugs</option>
                  <option value="Performance">Performance</option>
                  <option value="Code Quality">Code Quality</option>
                </select>
              </div>
              <div className="form-row">
                <label className="form-label">Severity</label>
                <select className="select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
              </div>
              <div className="form-row">
                <label className="form-label">Scope</label>
                <select className="select" value={scope} onChange={(e) => setScope(e.target.value)}>
                  <option value="team_standard">Team-wide Standard</option>
                  <option value="developer_preference">Developer Preference</option>
                  <option value="context_specific">Context-specific</option>
                </select>
              </div>
            </div>

            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving & Retaining..." : "Save Custom Standard"}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Custom & Learned Standards ({customStandards.length})</h2>
          </div>

          {loading ? (
            <div className="muted">Loading standards...</div>
          ) : customStandards.length === 0 ? (
            <div className="empty-state">
              No custom or learned rules yet. Inbuilt rules above are already active—accept suggestions or add team-specific rules on the left.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {customStandards.map((std) => (
                <div
                  key={std.id}
                  style={{
                    padding: "13px 14px",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: "var(--bg-app)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                      <SeverityBadge severity={std.severity} />
                      <span className="badge badge-neutral">{std.category}</span>
                      <span className="badge badge-neutral">{std.source}</span>
                      {std.retained_in_hindsight ? (
                        <span className="badge badge-memory">In Hindsight</span>
                      ) : (
                        <span className="badge badge-critical">Not Synced</span>
                      )}
                    </div>
                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      onClick={() => handleRemove(std.id)}
                    >
                      Remove
                    </button>
                  </div>
                  <div style={{ fontWeight: 600, fontSize: 14, marginTop: 8 }}>{std.title}</div>
                  <div style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 4 }}>
                    {std.rule_text}
                  </div>
                  {std.retention_error && (
                    <div style={{ fontSize: 11.5, color: "#fca5a5", marginTop: 6 }}>
                      Hindsight error: {std.retention_error}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
