<<<<<<< HEAD
# AI-Code-Review-Agent
AI-powered code review system using LLMs and datasets
=======
# CodeMind — The Self-Learning AI Code Review Agent

**CodeMind doesn't just review code. It remembers how your team wants code to be written and improves its reviews through experience.**

---

## 1. Problem Statement

Traditional AI code reviewers are stateless: they inspect every pull request or snippet in isolation. As a result, they:
- Repeat generic advice that your team already rejected.
- Forget team-specific architectural conventions and security standards.
- Miss opportunities to enforce lessons learned from past code reviews.

## 2. Solution & Unique Value Proposition

**CodeMind** is a persistent-memory AI code review agent built for engineering teams. It combines deterministic static analysis (**Python AST + Pylint + Semgrep Community Edition**), fast LLM reasoning (**Groq API**), structured local storage (**SQLite**), and long-term agent memory (**Hindsight Cloud**).

Every accepted fix, rejected suggestion (with rationale), and team coding standard is persisted in an isolated Hindsight memory bank (`retain`). On future reviews, CodeMind retrieves relevant team knowledge (`recall`) and passes it to Groq so recommendations explicitly reference established team rules. Teams can also run consolidated pattern synthesis (`reflect`) to surface recurring mistakes.

---

## 3. Architecture

```text
React + CSS Frontend (Vite)
        │
        ▼ HTTP (/api/*)
FastAPI Backend
  ├── Validation & Static Analysis Pipeline
  │     ├── Python AST (syntax, SQL concat, hardcoded secrets, eval/exec, bare except, mutable defaults)
  │     ├── Pylint (quality score & maintainability checks)
  │     └── Semgrep Community Edition (custom Python security YAML rules)
  ├── Persistent Agent Memory (Hindsight Cloud SDK: hindsight-client)
  │     ├── arecall()  -> retrieves team rules & past feedback before LLM review
  │     ├── aretain()  -> stores accepted fixes, rejected reasons, and manual standards
  │     └── areflect() -> synthesizes recurring mistakes and team practices
  ├── Groq LLM Service (openai/gpt-oss-120b / qwen/qwen3-32b)
  │     └── Generates structured findings (with optional Without-Memory baseline comparison)
  └── SQLite Database (SQLAlchemy)
        └── Persists reviews, findings, feedback logs, team profiles, and coding standards
```

---

## 4. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React 19 + CSS (Vite) |
| Backend | Python 3.12 + FastAPI |
| LLM | Groq API (`openai/gpt-oss-120b` / `qwen/qwen3-32b`) |
| Persistent Agent Memory | Hindsight Cloud (`hindsight-client`) |
| Database | SQLite (SQLAlchemy) |
| Code Analysis | Python AST + Pylint + Semgrep Community Edition |

---

## 5. Hindsight Memory Workflow

1. **Bank Isolation**: Each team/workspace maps to a dedicated Hindsight `bank_id` (default: `codemind-team`, or `codemind-team-<team_id>` for additional teams).
2. **Recall (`arecall`)**: Before calling Groq on a submission, CodeMind queries Hindsight with the file context, static findings, and code excerpt to retrieve relevant team standards and past feedback.
3. **Retain (`aretain`)**:
   - Accepting a suggestion retains the rule/correction in Hindsight (and optionally promotes it to Coding Standards).
   - Rejecting a suggestion with a reason retains the team preference/context so CodeMind avoids repeating unwanted advice.
   - Adding a manual Coding Standard retains it directly in Hindsight.
4. **Reflect (`areflect`)**: On the **Team Memory** page, admins/developers can trigger `Run Hindsight Reflect` to synthesize recurring issues and consolidated team conventions.

---

## 6. Setup Instructions

### Prerequisites
- Python 3.12+ (or `uv`)
- Node.js 20+ and npm
- A **Groq API key** from [console.groq.com](https://console.groq.com/)
- A **Hindsight Cloud API key** from [ui.hindsight.vectorize.io](https://ui.hindsight.vectorize.io)

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the repository root (or `backend/.env`):

```env
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-120b

HINDSIGHT_API_KEY=your_hindsight_api_key_here
HINDSIGHT_BASE_URL=https://api.hindsight.vectorize.io
HINDSIGHT_BANK_ID=codemind-team

DATABASE_URL=sqlite:///./codemind.db
```

> **Note:** Never commit `.env` to Git. `.gitignore` excludes `.env`, `*.db`, `backend/.venv/`, and `frontend/node_modules/`.

### 2. Backend Setup

```powershell
# From repository root (using existing backend\.venv or creating a new one)
uv venv backend\.venv --python 3.12
uv pip install -r backend\requirements.txt --python backend\.venv\Scripts\python.exe
# Optional (if Semgrep CE runs natively on your OS):
uv pip install semgrep --python backend\.venv\Scripts\python.exe
```

Start the FastAPI server from `backend/`:

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Frontend Setup

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## 7. Running Tests

From the repository root:

```powershell
backend\.venv\Scripts\pytest.exe tests -v
```

---

## 8. Key Hackathon Demo Scenario (Two-Review Memory Progression)

1. **First Review (`user_repo.py`)**:
   Submit:
   ```python
   def get_user(user_id):
       query = "SELECT * FROM users WHERE id = " + user_id
       return execute(query)
   ```
   - AST, Pylint, and Semgrep analyze the code; Groq flags SQL injection and recommends parameterized queries.
   - Click **Accept Suggestion** with scope **Team-wide Standard** (and note e.g. *"Always use parameterized SQL queries"*).
   - CodeMind saves the decision in SQLite and **retains** the standard in Hindsight.

2. **Second Review (`order_repo.py`)**:
   Enable **Include side-by-side comparison (Without Memory vs. With Hindsight Memory)** and submit:
   ```python
   def get_order(order_id):
       query = "SELECT * FROM orders WHERE id = " + order_id
       return execute(query)
   ```
   - Hindsight **recalls** the team's SQL parameterization rule from the first review.
   - CodeMind flags the violation **and explicitly links it to the remembered team rule**, while the **Without Memory** baseline shows a generic review without team-rule awareness.

3. **Team Memory Dashboard**:
   Open **Team Memory** to inspect live Hindsight memories, feedback history, recurring mistakes, and run **Hindsight Reflect**.

---

## 9. Deployment (Single-Server, Docker, Render, Railway)

FastAPI automatically serves the production React build (`frontend/dist`) when present, so CodeMind runs as a **single unified web service**.

### Local Production Mode (Single Port)
```powershell
npm --prefix frontend run build
backend\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```
Open `http://127.0.0.1:8000/`.

### Docker
```bash
docker build -t codemind .
docker run -p 8000:8000 --env-file .env codemind
```

### Render / Railway (via GitHub)
1. Push this repository to GitHub (`.env`, `*.db`, and `*.mp4` are excluded via `.gitignore`).
2. **Render**: Connect your GitHub repo using `render.yaml` (`runtime: docker`, health check `/api/health`) and set `GROQ_API_KEY` and `HINDSIGHT_API_KEY` in Render Environment Variables.
3. **Railway**: Connect your GitHub repo using `railway.json` (`builder: DOCKERFILE`) and set `GROQ_API_KEY`, `HINDSIGHT_API_KEY`, `HINDSIGHT_BASE_URL`, and `HINDSIGHT_BANK_ID`.
>>>>>>> be4f412 (Initial CodeMind production-ready deployment)
