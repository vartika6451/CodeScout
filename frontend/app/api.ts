export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export const UNAUTHORIZED_EVENT = "codescout:unauthorized";

/**
 * fetch wrapper for the CodeScout API: always sends the session cookie, adds
 * the CSRF header on non-GET requests, and signals the app on 401.
 */
export async function apiFetch(
  url: string,
  init: RequestInit = {}
): Promise<Response> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (method !== "GET" && method !== "HEAD") {
    headers.set("X-Requested-With", "CodeScout");
  }
  const res = await fetch(url, { ...init, headers, credentials: "include" });
  if (res.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  return res;
}
