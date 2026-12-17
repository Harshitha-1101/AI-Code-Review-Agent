import React from "react";
import {
  BookIcon,
  BrainIcon,
  BrandIcon,
  CodeIcon,
  DashboardIcon,
  HistoryIcon,
} from "./Icons";

const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", Icon: DashboardIcon },
  { id: "new-review", label: "New Code Review", Icon: CodeIcon },
  { id: "history", label: "Review History", Icon: HistoryIcon },
  { id: "memory", label: "Team Memory", Icon: BrainIcon },
  { id: "standards", label: "Coding Standards", Icon: BookIcon },
];

export default function Layout({ activePage, onNavigate, teamId, onTeamChange, health, children }) {
  const hindsightStatus = health?.hindsight?.status || "checking";
  const groqReady = health?.groq_configured;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <BrandIcon />
          </div>
          <div>
            <div className="brand-title">CodeMind</div>
            <div className="brand-sub">Self-Learning Reviewer</div>
          </div>
        </div>

        <nav className="nav-list" aria-label="Primary Navigation">
          {NAV_ITEMS.map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              className={`nav-item ${activePage === id ? "active" : ""}`}
              onClick={() => onNavigate(id)}
            >
              <Icon size={16} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="team-box">
            <label htmlFor="team-id-input">Team / Bank Scope</label>
            <input
              id="team-id-input"
              value={teamId}
              onChange={(e) => onTeamChange(e.target.value)}
              placeholder="default-team"
            />
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 11.5 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="muted">Groq LLM</span>
              <span className={`badge ${groqReady ? "badge-success" : "badge-critical"}`}>
                {groqReady ? "Ready" : "Key Missing"}
              </span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="muted">Hindsight</span>
              <span
                className={`badge ${
                  hindsightStatus === "connected"
                    ? "badge-memory"
                    : hindsightStatus === "unconfigured"
                      ? "badge-medium"
                      : "badge-critical"
                }`}
              >
                {hindsightStatus}
              </span>
            </div>
          </div>
        </div>
      </aside>

      <main className="main-area">{children}</main>
    </div>
  );
}
