const API_BASE = "/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    const message = data?.detail || data?.message || `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  getHealth: (teamId = "default-team") =>
    request(`/health?team_id=${encodeURIComponent(teamId)}`),

  getDashboard: (teamId = "default-team") =>
    request(`/dashboard?team_id=${encodeURIComponent(teamId)}`),

  submitReview: (payload) =>
    request("/review", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getReviews: (teamId = "default-team") =>
    request(`/reviews?team_id=${encodeURIComponent(teamId)}`),

  getReviewDetail: (reviewId) => request(`/reviews/${reviewId}`),

  submitFeedback: (payload) =>
    request("/feedback", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getMemory: (teamId = "default-team", reflect = false) =>
    request(`/memory?team_id=${encodeURIComponent(teamId)}&reflect=${reflect}`),

  reflectMemory: (teamId = "default-team", query = null) =>
    request("/memory/reflect", {
      method: "POST",
      body: JSON.stringify({ team_id: teamId, query }),
    }),

  addMemoryRule: (payload) =>
    request("/memory/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getSolutions: (teamId = "default-team") =>
    request(`/solutions?team_id=${encodeURIComponent(teamId)}`),

  addSolution: (payload) =>
    request("/solutions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getStandards: (teamId = "default-team") =>
    request(`/standards?team_id=${encodeURIComponent(teamId)}`),

  createStandard: (payload) =>
    request("/standards", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  toggleStandard: (standardId) =>
    request(`/standards/${standardId}/toggle`, {
      method: "PATCH",
    }),

  syncInbuiltStandards: (teamId = "default-team") =>
    request(`/standards/inbuilt/sync?team_id=${encodeURIComponent(teamId)}`, {
      method: "POST",
    }),

  deleteStandard: (standardId) =>
    request(`/standards/${standardId}`, {
      method: "DELETE",
    }),
};
