# CodeMind Hackathon Demo Script (3 Minutes)

## Opening Hook (20s)
"Every AI code reviewer today has amnesia. You tell it on Monday not to use string concatenation in SQL or to skip docstrings on small helpers—and by Tuesday it forgets. **CodeMind** is a self-learning AI code review agent powered by **Groq** and **Hindsight Cloud** persistent memory."

---

## Step 1: Show the Dashboard & Architecture (20s)
1. Open the **Dashboard** (`http://localhost:5173`).
2. Point out real-time SQLite metrics (Reviews, Critical/Security Issues, Accepted/Rejected Feedback, Learned Standards) and live **Groq + Hindsight** connection badges in the sidebar.
3. Explain the pipeline: **Python AST + Pylint + Semgrep CE -> Hindsight Recall -> Groq Review -> SQLite + Hindsight Retain**.

---

## Step 2: First Review — Teaching CodeMind (`get_user`) (50s)
1. Go to **New Code Review** and click the preset **Demo 1: get_user (SQLi)**:
   ```python
   def get_user(user_id):
       query = "SELECT * FROM users WHERE id = " + user_id
       return execute(query)
   ```
2. Click **Review Code**.
3. On **Review Results**:
   - Point out the deterministic static findings alongside Groq's structured Security finding recommending parameterized SQL queries.
   - Show the **Hindsight** banner indicating no prior matching rule existed yet.
   - Select **Team-wide Standard**, enter `"Always use parameterized SQL queries; never concatenate strings."`, and click **Accept Suggestion**.
   - Show the **Retained in Hindsight Memory** confirmation badge.

---

## Step 3: Second Review — Proving Memory Recall & Comparison (`get_order`) (60s)
1. Go to **New Code Review** and click **Demo 2: get_order (Memory Recall)**:
   ```python
   def get_order(order_id):
       query = "SELECT * FROM orders WHERE id = " + order_id
       return execute(query)
   ```
2. Ensure **Include side-by-side comparison (Without Memory vs. With Hindsight Memory)** is checked, then click **Review Code**.
3. On **Review Results**:
   - Point to the purple **Hindsight Memory Active** banner listing the recalled SQL rule from Review 1.
   - Scroll to the **Memory Comparison Panel**:
     - **WITHOUT MEMORY**: Generic AI review with no knowledge of team conventions.
     - **WITH HINDSIGHT MEMORY**: CodeMind flags `Violates Team Rule` and explicitly cites the team's previously established SQL standard.

---

## Step 4: Team Memory Transparency & Reflect (30s)
1. Open **Team Memory**.
2. Show the live Hindsight bank entries, Feedback History (accepted & rejected with reasons), and Recurring Mistakes.
3. Click **Run Hindsight Reflect** to show Hindsight synthesizing team-wide patterns and recurring issues.
4. Mention **Memory Isolation**: switching the `Team / Bank Scope` in the sidebar creates an isolated Hindsight bank so teams never mix standards.
