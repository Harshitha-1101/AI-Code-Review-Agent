import React, { useEffect, useMemo, useState } from "react";
import ComparisonPanel from "../components/ComparisonPanel";
import FindingCard from "../components/FindingCard";
import { BrainIcon, ShieldIcon } from "../components/Icons";
import { api } from "../services/api";

const CATEGORIES = ["Security", "Bugs", "Performance", "Code Quality", "Team Standards"];
const SEVERITIES = ["All", "Critical", "High", "Medium", "Low", "Informational"];

export default function ReviewResults({ reviewId, initialReview, onNavigate }) {
  const [review, setReview] = useState(initialReview || null);
  const [loading, setLoading] = useState(!initialReview);
  const [error, setError] = useState(null);
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [severityFilter, setSeverityFilter] = useState("All");
  const [showRecalled, setShowRecalled] = useState(true);

  useEffect(() => {
    if (initialReview && initialReview.id === reviewId) {
      setReview(initialReview);
      setLoading(false);
      return;
    }
    if (!reviewId) return;
    let active = true;
    setLoading(true);
    setError(null);
    api
      .getReviewDetail(reviewId)
      .then((res) => {
        if (active) setReview(res);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reviewId, initialReview]);

  const filteredFindings = useMemo(() => {
    if (!review) return [];
    return review.findings.filter((f) => {
      if (categoryFilter !== "All" && f.category !== categoryFilter) return false;
      if (severityFilter !== "All" && f.severity !== severityFilter) return false;
      return true;
    });
  }, [review, categoryFilter, severityFilter]);

  const groupedFindings = useMemo(() => {
    const groups = {};
    for (const cat of CATEGORIES) {
      const items = filteredFindings.filter((f) => f.category === cat);
      if (items.length > 0) {
        groups[cat] = items;
      }
    }
    return groups;
  }, [filteredFindings]);

  const handleFeedbackSaved = (findingId, res) => {
    setReview((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        findings: prev.findings.map((f) =>
          f.id === findingId
            ? {
                ...f,
                feedback_status: res.decision,
                feedback_reason: res.reason,
                feedback_scope: res.scope,
                retained_in_hindsight: res.retained_in_hindsight,
              }
            : f
        ),
      };
    });
  };

  if (loading) return <div className="card">Loading review report...</div>;
  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!review) return <div className="empty-state">Select a review from history or submit new code.</div>;

  const { static_tools: tools } = review;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            Review Report: <span className="mono">{review.file_name}</span>
          </h1>
          <p className="page-subtitle">
            Language: <span className="mono">{review.language}</span> · Model:{" "}
            <span className="mono">{review.llm_model}</span> · Team:{" "}
            <span className="mono">{review.team_id}</span> · Bank:{" "}
            <span className="mono">{review.bank_id}</span> ·{" "}
            {new Date(review.created_at).toLocaleString()}
          </p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn" onClick={() => onNavigate("memory")}>
            <BrainIcon size={15} />
            Inspect Team Memory
          </button>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate("new-review")}>
            Review Another File
          </button>
        </div>
      </div>

      {/* Hindsight Memory Status Banner */}
      {review.memory_used ? (
        <div className="alert alert-memory">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
            <div>
              <strong>Hindsight Memory Active:</strong> Recalled{" "}
              <strong>{review.recalled_memories.length}</strong> relevant team memory item(s) from bank{" "}
              <span className="mono">{review.bank_id}</span> to personalize this review.
            </div>
            <button
              type="button"
              className="btn btn-sm btn-memory"
              onClick={() => setShowRecalled((v) => !v)}
            >
              {showRecalled ? "Hide Recalled" : "Show Recalled"}
            </button>
          </div>
          {showRecalled && (
            <ul style={{ margin: "10px 0 0", paddingLeft: 18 }}>
              {review.recalled_memories.map((m, idx) => (
                <li key={idx} style={{ marginBottom: 4 }}>
                  <span className="mono" style={{ fontSize: 11.5, opacity: 0.85 }}>
                    [{m.type || "memory"}]
                  </span>{" "}
                  {m.text}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : review.memory_status === "connected" ? (
        <div className="alert" style={{ background: "var(--bg-surface)" }}>
          <strong>Hindsight Connected:</strong> No matching prior memories were found in bank{" "}
          <span className="mono">{review.bank_id}</span> yet. Accept or reject findings below to teach CodeMind!
        </div>
      ) : (
        <div className="alert alert-warning">
          <strong>Memory Unavailable ({review.memory_status}):</strong>{" "}
          {review.memory_error || "Hindsight could not be reached for this review."}
        </div>
      )}

      {/* Auto-Detected Solved Issues */}
      {review.verified_resolutions?.length > 0 && (
        <div className="alert alert-success">
          <strong>Self-Learning Verified Fix Detected:</strong> Compared against your previous submission of{" "}
          <span className="mono">{review.file_name}</span>, CodeMind verified you solved{" "}
          <strong>{review.verified_resolutions.length}</strong> prior issue(s) and retained the winning solution method:
          <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
            {review.verified_resolutions.map((res, idx) => (
              <li key={idx}>
                <strong>{res.problem_title}</strong> ({res.category}) — Winning Method:{" "}
                <span className="mono">{res.solution_method}</span>{" "}
                {res.retained_in_hindsight ? "(Retained in Hindsight)" : "(Saved locally)"}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Proven Best Methods Used */}
      {review.proven_solutions_used?.length > 0 && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-header" style={{ marginBottom: 8 }}>
            <h2 className="card-title">Proven Best Solution Methods Applied</h2>
            <span className="badge badge-success">Learned Track Record</span>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {review.proven_solutions_used.map((sol) => (
              <span key={sol.id} className="badge badge-neutral">
                {sol.solution_method} · {sol.effectiveness_score}% ({sol.times_accepted} acc, {sol.times_verified_solved} solved)
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Executive Summary & Static Analysis Tools */}
      <div className="grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <div className="card-header">
            <h2 className="card-title">Executive Summary</h2>
            <span className="badge badge-neutral">{review.findings.length} finding(s)</span>
          </div>
          <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6, color: "var(--text-secondary)" }}>
            {review.summary}
          </p>
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title">
              <ShieldIcon size={16} />
              Static Analysis Pipeline
            </h2>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>{review.language === "python" ? "Python AST" : "Universal Pattern Scan"}</span>
              <span className={`badge ${tools.ast_valid_syntax ? "badge-success" : "badge-critical"}`}>
                {tools.ast_status}
              </span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>Pylint</span>
              <span className={`badge ${tools.pylint_status === "completed" ? "badge-success" : "badge-medium"}`}>
                {tools.pylint_status}
                {tools.pylint_score !== null && tools.pylint_score !== undefined
                  ? ` (${tools.pylint_score}/10)`
                  : ""}
              </span>
            </div>
            {tools.pylint_skipped_reason && (
              <div className="muted" style={{ fontSize: 11.5 }}>{tools.pylint_skipped_reason}</div>
            )}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>Semgrep CE</span>
              <span className={`badge ${tools.semgrep_status === "completed" ? "badge-success" : "badge-medium"}`}>
                {tools.semgrep_status}
              </span>
            </div>
            {tools.semgrep_skipped_reason && (
              <div className="muted" style={{ fontSize: 11.5 }}>{tools.semgrep_skipped_reason}</div>
            )}
          </div>
        </div>
      </div>

      {/* Comparison Panel */}
      {review.comparison_without_memory && (
        <ComparisonPanel
          baseline={review.comparison_without_memory}
          withMemoryFindings={review.findings}
          withMemorySummary={review.summary}
        />
      )}

      {/* Filters */}
      <div className="filter-bar">
        <span className="form-label">Filter:</span>
        <select
          className="select"
          style={{ width: "auto" }}
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          aria-label="Filter by category"
        >
          <option value="All">All Categories</option>
          {CATEGORIES.map((cat) => (
            <option key={cat} value={cat}>{cat}</option>
          ))}
        </select>
        <select
          className="select"
          style={{ width: "auto" }}
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          aria-label="Filter by severity"
        >
          {SEVERITIES.map((sev) => (
            <option key={sev} value={sev}>{sev === "All" ? "All Severities" : sev}</option>
          ))}
        </select>
        <span className="muted" style={{ fontSize: 12.5 }}>
          Showing {filteredFindings.length} of {review.findings.length} findings
        </span>
      </div>

      {/* Categorized Findings */}
      {filteredFindings.length === 0 ? (
        <div className="empty-state">No findings match the selected filters.</div>
      ) : (
        Object.entries(groupedFindings).map(([category, items]) => (
          <div key={category} style={{ marginBottom: 24 }}>
            <h2 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, color: "var(--text-primary)" }}>
              {category} ({items.length})
            </h2>
            {items.map((finding) => (
              <FindingCard
                key={finding.id || finding.title}
                finding={finding}
                onFeedbackSaved={handleFeedbackSaved}
              />
            ))}
          </div>
        ))
      )}

      <div className="card" style={{ marginTop: 20 }}>
        <div className="card-header">
          <h2 className="card-title">Submitted Source Code</h2>
        </div>
        <pre className="code-block" style={{ marginTop: 0 }}>{review.code}</pre>
      </div>
    </div>
  );
}
