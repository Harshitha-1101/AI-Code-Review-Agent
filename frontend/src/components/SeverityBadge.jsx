import React from "react";

const SEVERITY_CLASS = {
  Critical: "badge badge-critical",
  High: "badge badge-high",
  Medium: "badge badge-medium",
  Low: "badge badge-low",
  Informational: "badge badge-info",
};

export function SeverityBadge({ severity }) {
  return <span className={SEVERITY_CLASS[severity] || "badge badge-neutral"}>{severity}</span>;
}

export function SourceBadge({ source }) {
  const labels = {
    static_ast: "Static AST",
    static_pattern: "Pattern Scan",
    static_pylint: "Pylint",
    static_semgrep: "Semgrep CE",
    llm_groq: "Groq AI",
    hybrid: "Static + Groq AI",
  };
  return <span className="badge badge-neutral">{labels[source] || source}</span>;
}
