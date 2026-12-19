// Thin fetch wrapper with httpOnly cookie support and slow-request detection after 5 seconds.

const API_BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/$/, "");

let slowListeners = new Set();

export function subscribeSlowRequest(listener) {
  slowListeners.add(listener);
  return () => slowListeners.delete(listener);
}

function notifySlow(isSlow) {
  slowListeners.forEach((fn) => fn(isSlow));
}

export async function apiRequest(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const isFormData = options.body instanceof FormData;

  const headers = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(options.headers || {}),
  };

  // Notify loading UI only when a request exceeds 5 seconds so fast responses stay clean.
  const slowTimer = setTimeout(() => notifySlow(true), 5000);

  try {
    const res = await fetch(url, {
      ...options,
      headers,
      credentials: "include",
    });

    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : null;

    if (!res.ok) {
      const detail = data?.detail || `Request failed (${res.status})`;
      const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
      err.status = res.status;
      err.data = data;
      err.missing_platform = data?.missing_platform || null;
      throw err;
    }

    return data;
  } finally {
    clearTimeout(slowTimer);
    notifySlow(false);
  }
}

export const api = {
  get: (path) => apiRequest(path, { method: "GET" }),
  post: (path, body) =>
    apiRequest(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body ?? {}),
    }),
  put: (path, body) =>
    apiRequest(path, {
      method: "PUT",
      body: JSON.stringify(body ?? {}),
    }),
  del: (path, body) =>
    apiRequest(path, {
      method: "DELETE",
      body: body ? JSON.stringify(body) : undefined,
    }),
};
