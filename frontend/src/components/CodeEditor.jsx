import React, { useMemo, useRef } from "react";

const KEYWORDS = new Set([
  // Python
  "False", "None", "True", "and", "as", "assert", "async", "await", "break", "class",
  "continue", "def", "del", "elif", "else", "except", "finally", "for", "from", "global",
  "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise", "return",
  "try", "while", "with", "yield",
  // JS / TS / Java / C / C++ / C# / Go / Rust / PHP / Ruby
  "const", "let", "var", "function", "export", "default", "new", "this", "super", "extends",
  "implements", "interface", "type", "enum", "public", "private", "protected", "static",
  "final", "void", "null", "true", "false", "throw", "throws", "catch", "switch", "case",
  "struct", "package", "func", "go", "defer", "chan", "select", "fn", "mut", "pub", "impl",
  "use", "mod", "match", "using", "namespace", "include", "end", "do", "then",
  // SQL
  "SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES", "UPDATE", "SET", "DELETE", "JOIN",
  "LEFT", "RIGHT", "INNER", "ON", "ORDER", "BY", "GROUP", "LIMIT", "CREATE", "TABLE",
]);

const BUILTINS = new Set([
  "abs", "all", "any", "bool", "dict", "enumerate", "eval", "exec", "float", "int", "len",
  "list", "map", "max", "min", "open", "print", "range", "set", "sorted", "str", "sum",
  "tuple", "type", "zip", "Exception", "ValueError", "TypeError", "KeyError",
  "console", "Promise", "Array", "Object", "String", "Number", "JSON", "Math", "Error",
  "System", "fmt", "println", "printf", "require", "process", "env",
]);

const TOKEN_RE =
  /(#[^\n]*|\/\/[^\n]*|\/\*[\s\S]*?\*\/|--[^\n]*)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|(@[A-Za-z_][A-Za-z0-9_.]*)|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_][A-Za-z0-9_]*\b)/g;

function highlightCode(code) {
  const parts = [];
  let lastIndex = 0;
  let match;
  TOKEN_RE.lastIndex = 0;

  while ((match = TOKEN_RE.exec(code)) !== null) {
    if (match.index > lastIndex) {
      parts.push(code.slice(lastIndex, match.index));
    }
    const [full, comment, str, decorator, num, ident] = match;
    if (comment) {
      parts.push(<span key={match.index} className="tok-com">{full}</span>);
    } else if (str) {
      parts.push(<span key={match.index} className="tok-str">{full}</span>);
    } else if (decorator) {
      parts.push(<span key={match.index} className="tok-dec">{full}</span>);
    } else if (num) {
      parts.push(<span key={match.index} className="tok-num">{full}</span>);
    } else if (ident) {
      if (KEYWORDS.has(ident) || KEYWORDS.has(ident.toUpperCase() === ident ? ident : "")) {
        parts.push(<span key={match.index} className="tok-kw">{full}</span>);
      } else if (BUILTINS.has(ident)) {
        parts.push(<span key={match.index} className="tok-bi">{full}</span>);
      } else {
        parts.push(full);
      }
    }
    lastIndex = TOKEN_RE.lastIndex;
  }
  if (lastIndex < code.length) {
    parts.push(code.slice(lastIndex));
  }
  if (code.endsWith("\n")) {
    parts.push("\n");
  }
  return parts;
}

export default function CodeEditor({ value, onChange, placeholder }) {
  const textareaRef = useRef(null);
  const lines = useMemo(() => {
    const count = Math.max(12, value.split("\n").length);
    return Array.from({ length: count }, (_, idx) => idx + 1);
  }, [value]);

  const highlighted = useMemo(() => highlightCode(value || ""), [value]);

  const handleKeyDown = (e) => {
    if (e.key === "Tab") {
      e.preventDefault();
      const el = textareaRef.current;
      if (!el) return;
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const next = value.slice(0, start) + "    " + value.slice(end);
      onChange(next);
      requestAnimationFrame(() => {
        el.selectionStart = el.selectionEnd = start + 4;
      });
    }
  };

  return (
    <div className="code-editor-shell">
      <div className="code-gutter" aria-hidden="true">
        {lines.map((n) => (
          <div key={n}>{n}</div>
        ))}
      </div>
      <div className="code-stage">
        <pre className="code-highlight" aria-hidden="true">
          {value ? highlighted : <span className="tok-com">{placeholder}</span>}
        </pre>
        <textarea
          ref={textareaRef}
          className="code-textarea"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          spellCheck={false}
          autoCapitalize="off"
          autoComplete="off"
          autoCorrect="off"
          aria-label="Source code input"
        />
      </div>
    </div>
  );
}
