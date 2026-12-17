import React from "react";
import { BrainIcon } from "./Icons";
import { SeverityBadge } from "./SeverityBadge";

export default function ComparisonPanel({ baseline, withMemoryFindings, withMemorySummary }) {
  if (!baseline) return null;

  return (
    <div className="card" style={{ marginBottom: 20, borderColor: "var(--memory-border)" }}>
      <div className="card-header">
        <h2 className="card-title">
          <BrainIcon size={17} />
          Memory Comparison: Generic AI vs. CodeMind (with Hindsight)
        </h2>
        <span className="badge badge-memory">Hackathon Demo Comparison</span>
      </div>

      <div className="comparison-grid" style={{ marginBottom: 0 }}>
        <div className="card" style={{ background: "var(--bg-app)" }}>
          <div className="card-header">
            <span className="badge badge-neutral">WITHOUT MEMORY (Generic AI)</span>
            <span className="muted" style={{ fontSize: 12 }}>
              {baseline.findings.length} finding(s)
            </span>
          </div>
          <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 0 }}>
            {baseline.summary}
          </p>
          {baseline.findings.map((f, idx) => (
            <div
              key={idx}
              style={{
                padding: "10px 12px",
                borderRadius: 8,
                border: "1px solid var(--border)",
                marginBottom: 8,
              }}
            >
              <div style={{ display: "flex", gap: 6, alignItems: "center", marginBottom: 6 }}>
                <SeverityBadge severity={f.severity} />
                <span className="badge badge-neutral">{f.category}</span>
              </div>
              <div style={{ fontWeight: 600, fontSize: 13 }}>{f.title}</div>
              <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
                {f.explanation}
              </div>
            </div>
          ))}
        </div>

        <div
          className="card"
          style={{ background: "var(--bg-app)", borderColor: "var(--memory-border)" }}
        >
          <div className="card-header">
            <span className="badge badge-memory">WITH HINDSIGHT MEMORY (CodeMind)</span>
            <span className="muted" style={{ fontSize: 12 }}>
              {withMemoryFindings.length} finding(s)
            </span>
          </div>
          <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 0 }}>
            {withMemorySummary}
          </p>
          {withMemoryFindings.map((f, idx) => (
            <div
              key={idx}
              style={{
                padding: "10px 12px",
                borderRadius: 8,
                border: f.violates_team_rule
                  ? "1px solid var(--memory-border)"
                  : "1px solid var(--border)",
                background: f.violates_team_rule ? "rgba(139, 92, 246, 0.06)" : "transparent",
                marginBottom: 8,
              }}
            >
              <div
                style={{
                  display: "flex",
                  gap: 6,
                  alignItems: "center",
                  flexWrap: "wrap",
                  marginBottom: 6,
                }}
              >
                <SeverityBadge severity={f.severity} />
                <span className="badge badge-neutral">{f.category}</span>
                {f.violates_team_rule && (
                  <span className="badge badge-memory">Team Rule Applied</span>
                )}
              </div>
              <div style={{ fontWeight: 600, fontSize: 13 }}>{f.title}</div>
              <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
                {f.explanation}
              </div>
              {f.memory_reference && (
                <div style={{ fontSize: 12, color: "#d8b4fe", marginTop: 6 }}>
                  <strong>Memory Link:</strong> {f.memory_reference}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
