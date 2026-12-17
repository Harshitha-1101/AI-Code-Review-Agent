import React, { useState } from "react";
import CodeEditor from "../components/CodeEditor";
import { BrainIcon, CodeIcon } from "../components/Icons";
import { api } from "../services/api";

const LANGUAGES = [
  { value: "auto", label: "Auto-detect from file name" },
  { value: "python", label: "Python" },
  { value: "javascript", label: "JavaScript / Node.js" },
  { value: "typescript", label: "TypeScript" },
  { value: "java", label: "Java" },
  { value: "cpp", label: "C++" },
  { value: "c", label: "C" },
  { value: "csharp", label: "C#" },
  { value: "go", label: "Go" },
  { value: "rust", label: "Rust" },
  { value: "php", label: "PHP" },
  { value: "ruby", label: "Ruby" },
  { value: "kotlin", label: "Kotlin" },
  { value: "swift", label: "Swift" },
  { value: "sql", label: "SQL" },
  { value: "bash", label: "Bash / Shell" },
];

const DEMO_PRESETS = [
  {
    id: "demo-1",
    label: "Demo 1: Python get_user (SQLi)",
    fileName: "user_repo.py",
    language: "python",
    description: "Fetch a user record by user_id from the database.",
    code: `def get_user(user_id):\n    query = "SELECT * FROM users WHERE id = " + user_id\n    return execute(query)\n`,
  },
  {
    id: "demo-2",
    label: "Demo 2: Python get_order (Recall)",
    fileName: "order_repo.py",
    language: "python",
    description: "Fetch an order record by order_id — tests Hindsight recall of SQL rule.",
    code: `def get_order(order_id):\n    query = "SELECT * FROM orders WHERE id = " + order_id\n    return execute(query)\n`,
  },
  {
    id: "js-node",
    label: "JavaScript / Node (SQLi + eval)",
    fileName: "userController.js",
    language: "javascript",
    description: "Express route handler querying user data and evaluating filter.",
    code: `const express = require("express");\n\nfunction getUser(req, db) {\n    const query = "SELECT * FROM users WHERE id = " + req.params.id;\n    const filterFn = eval(req.query.filter);\n    return db.query(query).then(filterFn);\n}\n`,
  },
  {
    id: "java-service",
    label: "Java (Secret + SQL)",
    fileName: "AuthService.java",
    language: "java",
    description: "User authentication lookup service.",
    code: `public class AuthService {\n    private static final String API_SECRET = "sk_live_java_demo_1234";\n\n    public ResultSet findUser(Statement stmt, String username) throws SQLException {\n        String sql = "SELECT * FROM accounts WHERE username = '" + username + "'";\n        return stmt.executeQuery(sql);\n    }\n}\n`,
  },
  {
    id: "go-handler",
    label: "Go (Query + Error Handling)",
    fileName: "orders.go",
    language: "go",
    description: "Fetch order details from PostgreSQL.",
    code: `package orders\n\nimport "database/sql"\n\nfunc GetOrder(db *sql.DB, orderID string) (*sql.Rows, error) {\n    query := "SELECT * FROM orders WHERE id = " + orderID\n    rows, _ := db.Query(query)\n    return rows, nil\n}\n`,
  },
];

export default function NewReview({ teamId, onReviewCreated }) {
  const [fileName, setFileName] = useState("user_repo.py");
  const [language, setLanguage] = useState("auto");
  const [description, setDescription] = useState("");
  const [code, setCode] = useState(DEMO_PRESETS[0].code);
  const [compareWithoutMemory, setCompareWithoutMemory] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const applyPreset = (preset) => {
    setFileName(preset.fileName);
    setLanguage(preset.language);
    setDescription(preset.description);
    setCode(preset.code);
    setError(null);
  };

  const handleReset = () => {
    setFileName("snippet.py");
    setLanguage("auto");
    setDescription("");
    setCode("");
    setError(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!code.trim()) {
      setError("Please enter source code before running a review.");
      return;
    }
    if (!fileName.trim()) {
      setError("Please enter a file name.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const review = await api.submitReview({
        code,
        file_name: fileName.trim(),
        description: description.trim(),
        language,
        team_id: teamId,
        compare_without_memory: compareWithoutMemory,
      });
      onReviewCreated(review);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">New Code Review</h1>
          <p className="page-subtitle">
            Supports any programming language (Python, JavaScript/TypeScript, Java, Go, C/C++, C#, Rust, PHP, SQL, and more). Runs static/pattern analysis, recalls team knowledge from Hindsight, and generates an AI review via Groq.
          </p>
        </div>
      </div>

      <div className="card">
        <div style={{ marginBottom: 14 }}>
          <div className="form-label" style={{ marginBottom: 8 }}>
            Demo & Multi-Language Test Scenarios
          </div>
          <div className="preset-strip">
            {DEMO_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="btn btn-sm"
                onClick={() => applyPreset(preset)}
                disabled={submitting}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="grid-3">
            <div className="form-row">
              <label className="form-label" htmlFor="file-name-input">
                File Name
              </label>
              <input
                id="file-name-input"
                className="input mono"
                value={fileName}
                onChange={(e) => setFileName(e.target.value)}
                placeholder="e.g. user_repo.py, app.js, Auth.java"
                disabled={submitting}
              />
            </div>

            <div className="form-row">
              <label className="form-label" htmlFor="language-select">
                Programming Language
              </label>
              <select
                id="language-select"
                className="select"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                disabled={submitting}
              >
                {LANGUAGES.map((lang) => (
                  <option key={lang.value} value={lang.value}>
                    {lang.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-row">
              <label className="form-label" htmlFor="description-input">
                Context / Description (Optional)
              </label>
              <input
                id="description-input"
                className="input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="What does this module or change do?"
                disabled={submitting}
              />
            </div>
          </div>

          <div className="form-row">
            <label className="form-label">Source Code</label>
            <CodeEditor
              value={code}
              onChange={setCode}
              placeholder="// Paste source code in any language here..."
            />
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 14,
              flexWrap: "wrap",
              marginTop: 16,
            }}
          >
            <label
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                fontSize: 13,
                color: "var(--text-secondary)",
                cursor: "pointer",
              }}
            >
              <input
                type="checkbox"
                checked={compareWithoutMemory}
                onChange={(e) => setCompareWithoutMemory(e.target.checked)}
                disabled={submitting}
              />
              <BrainIcon size={15} />
              <span>Include side-by-side comparison (Without Memory vs. With Hindsight Memory)</span>
            </label>

            <div className="header-actions">
              <button
                type="button"
                className="btn"
                onClick={handleReset}
                disabled={submitting}
              >
                Clear / Reset
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                <CodeIcon size={15} />
                {submitting ? "Analyzing & Recalling Memory..." : "Review Code"}
              </button>
            </div>
          </div>

          {error && (
            <div className="alert alert-danger" style={{ marginTop: 16, marginBottom: 0 }}>
              {error}
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
