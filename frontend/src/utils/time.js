// Utilities for converting backend UTC timestamps into IST (Asia/Kolkata) for display.

/**
 * Parse a UTC ISO timestamp from the backend.
 * The backend stores naive UTC datetimes, so if no 'Z' or offset is present we append 'Z'.
 */
export function parseUtcDate(utcStr) {
  if (!utcStr) return null;
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(utcStr);
  return new Date(hasZone ? utcStr : `${utcStr}Z`);
}

export function formatIST(utcStr, options = {}) {
  const date = parseUtcDate(utcStr);
  if (!date || Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    ...options,
  }) + " IST";
}

export function formatISTTimeOnly(dateObj) {
  if (!dateObj) return "—";
  return dateObj.toLocaleTimeString("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }) + " IST";
}
