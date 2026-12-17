import React, { useEffect, useState } from "react";
import { api } from "../services/api";

export default function ReviewHistory({ teamId, onOpenReview, onNavigate }) {
  const [reviews, setReviews] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getReviews(teamId)
      .then((res) => setReviews(res))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [teamId]);

  const filtered = reviews.filter((r) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      r.file_name.toLowerCase().includes(q) ||
      r.summary.toLowerCase().includes(q) ||
      r.description.toLowerCase().includes(q)
    );
  });

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Review History</h1>
          <p className="page-subtitle">
            All persisted code reviews for team <span className="mono">{teamId}</span>.
          </p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => onNavigate("new-review")}>
          New Code Review
        </button>
      </div>

      <div className="card">
        <div className="filter-bar">
          <input
            type="text"
            className="input"
            style={{ maxWidth: 360 }}
            placeholder="Search by file name, summary, or context..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {loading ? (
          <div className="muted">Loading review history...</div>
        ) : error ? (
          <div className="alert alert-danger">{error}</div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">No matching reviews found.</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Summary</th>
                  <th>Issues</th>
                  <th>Memory</th>
                  <th>Feedback</th>
                  <th>Model</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((rev) => (
                  <tr key={rev.id} className="clickable" onClick={() => onOpenReview(rev.id)}>
                    <td>
                      <div className="mono" style={{ fontWeight: 600 }}>{rev.file_name}</div>
                      <div className="muted" style={{ fontSize: 11.5 }}>
                        {new Date(rev.created_at).toLocaleString()}
                      </div>
                    </td>
                    <td style={{ maxWidth: 380, color: "var(--text-secondary)" }}>
                      {rev.summary.slice(0, 140)}
                      {rev.summary.length > 140 ? "..." : ""}
                    </td>
                    <td>
                      <div>{rev.finding_count} total</div>
                      <div style={{ display: "flex", gap: 4, marginTop: 4 }}>
                        {rev.critical_count > 0 && (
                          <span className="badge badge-critical">{rev.critical_count} crit</span>
                        )}
                        {rev.security_count > 0 && (
                          <span className="badge badge-high">{rev.security_count} sec</span>
                        )}
                      </div>
                    </td>
                    <td>
                      {rev.memory_used ? (
                        <span className="badge badge-memory">Recalled</span>
                      ) : (
                        <span className="badge badge-neutral">{rev.memory_status}</span>
                      )}
                    </td>
                    <td className="muted">
                      +{rev.accepted_count} / -{rev.rejected_count}
                    </td>
                    <td className="mono" style={{ fontSize: 11.5 }}>{rev.llm_model}</td>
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
