import React, { useState } from "react";
import { api } from "../services/api";
import { BrainIcon } from "./Icons";
import { SeverityBadge, SourceBadge } from "./SeverityBadge";

export default function FindingCard({ finding, onFeedbackSaved }) {
  const [reason, setReason] = useState(finding.feedback_reason || "");
  const [solutionMethod, setSolutionMethod] = useState("");
  const [scope, setScope] = useState(finding.feedback_scope || "team_standard");
  const [submitting, setSubmitting] = useState(false);
  const [feedbackResult, setFeedbackResult] = useState(null);
  const [error, setError] = useState(null);

  const status = feedbackResult?.decision || finding.feedback_status || "pending";
  const retained =
    feedbackResult !== null
      ? feedbackResult.retained_in_hindsight
      : finding.retained_in_hindsight;
  const retentionErr = feedbackResult?.retention_error;

  const handleDecision = async (decision) => {
    if (!finding.id) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.submitFeedback({
        finding_id: finding.id,
        decision,
        reason,
        scope,
        solution_method: solutionMethod,
        promote_to_standard: decision === "accepted" && scope === "team_standard",
      });
      setFeedbackResult(res);
      if (onFeedbackSaved) {
        onFeedbackSaved(finding.id, res);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={`finding-card ${finding.violates_team_rule ? "memory-hit" : ""}`}>
      <div className="finding-meta">
        <SeverityBadge severity={finding.severity} />
        <span className="badge badge-neutral">{finding.category}</span>
        <SourceBadge source={finding.source} />
        {finding.line_number ? (
          <span className="badge badge-neutral mono">Line {finding.line_number}</span>
        ) : null}
        {finding.violates_team_rule ? (
          <span className="badge badge-memory">
            <BrainIcon size={12} />
            Recalled Team Rule
          </span>
        ) : null}
        {status === "accepted" && <span className="badge badge-success">Accepted</span>}
        {status === "rejected" && <span className="badge badge-critical">Rejected</span>}
      </div>

      <h3 className="finding-title">{finding.title}</h3>

      {finding.memory_reference && (
        <div className="alert alert-memory" style={{ marginBottom: 12 }}>
          <strong>Hindsight Memory Match:</strong> {finding.memory_reference}
        </div>
      )}

      <div className="finding-section">
        <strong>Explanation:</strong> {finding.explanation}
      </div>

      {finding.why_it_matters && (
        <div className="finding-section">
          <strong>Why it matters:</strong> {finding.why_it_matters}
        </div>
      )}

      {finding.suggested_correction && (
        <div className="finding-section">
          <strong>Suggested correction:</strong>
          <pre className="code-block">{finding.suggested_correction}</pre>
        </div>
      )}

      {finding.id && (
        <div className="feedback-bar">
          <div className="feedback-controls">
            <select
              className="select"
              style={{ width: "auto", minWidth: 205 }}
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              disabled={submitting}
              aria-label="Feedback rule scope"
            >
              <option value="team_standard">Team-wide Standard</option>
              <option value="developer_preference">Developer Preference</option>
              <option value="context_specific">Context-specific Decision</option>
            </select>
            <input
              type="text"
              className="input"
              style={{ flex: 1, minWidth: 200 }}
              placeholder="Optional reason or team rule note (recommended for rejections)..."
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              disabled={submitting}
            />
            <input
              type="text"
              className="input"
              style={{ width: 210 }}
              placeholder="Solution method (optional)..."
              value={solutionMethod}
              onChange={(e) => setSolutionMethod(e.target.value)}
              disabled={submitting}
            />
            <button
              type="button"
              className="btn btn-success btn-sm"
              onClick={() => handleDecision("accepted")}
              disabled={submitting}
            >
              Accept Suggestion
            </button>
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={() => handleDecision("rejected")}
              disabled={submitting}
            >
              Reject Suggestion
            </button>
          </div>

          {error && <div className="alert alert-danger" style={{ margin: 0 }}>{error}</div>}

          {status !== "pending" && (
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", fontSize: 12 }}>
              {retained ? (
                <span className="badge badge-memory">Retained in Hindsight Memory</span>
              ) : retentionErr ? (
                <span className="badge badge-critical">Hindsight Retention Failed: {retentionErr}</span>
              ) : feedbackResult?.retention_status === "skipped_no_reason" ? (
                <span className="badge badge-neutral">
                  Saved to SQLite only (add a reason to retain context-specific feedback)
                </span>
              ) : null}
              {feedbackResult?.standard_created_id ? (
                <span className="badge badge-success">Added to Team Coding Standards</span>
              ) : null}
              {feedbackResult?.solution_method ? (
                <span className="badge badge-neutral">Method Tracked: {feedbackResult.solution_method}</span>
              ) : null}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
