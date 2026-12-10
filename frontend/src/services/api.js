
// Empty by default: requests go to the same origin. In development Vite
// proxies /api to Flask (see vite.config.js); when Flask serves the built app
// there is nothing to configure. Set VITE_API_BASE_URL only if the API lives on
// a different host, e.g. VITE_API_BASE_URL=https://my-api.onrender.com
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

// Mining can take several seconds, and a free host may need about a minute to
// wake from sleep, so the limit is generous.
const REQUEST_TIMEOUT_MS = 90_000;

async function request(endpoint, options = {}) {
  let response;

  try {
    response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch (err) {
    if (err?.name === "TimeoutError") {
      throw new Error(
        "The server took too long to respond. If it was idle it may still be waking up; wait a minute and try again.",
        { cause: err }
      );
    }
    throw new Error(
      "Cannot connect to the API. Check that the backend is running.",
      { cause: err }
    );
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      data.error || data.message || `Request failed (${response.status})`
    );
  }

  return data;
}

export function checkHealth() {
  return request("/api/health");
}

export function getDatasetStats() {
  return request("/api/dataset/stats");
}

export function getDatasetPreview(n = 10) {
  return request(`/api/dataset/preview?n=${n}`);
}

export function minePatterns({
  min_support,
  min_confidence,
  exclude = [],
  max_k = 4,
  target = null,
  min_lift = null,
}) {
  return request("/api/mine", {
    method: "POST",
    body: JSON.stringify({
      min_support,
      min_confidence,
      exclude,
      max_k,
      target,
      min_lift,
      // The dashboard only needs the itemset count, not the full list.
      include_itemsets: false,
    }),
  });
}
