const fallback = new URL(window.location.origin);
fallback.port = "8000";
export const apiBase = (import.meta.env.VITE_API_BASE_URL || fallback.origin).replace(/\/$/, "");
const ws = new URL(apiBase, window.location.origin);
ws.protocol = ws.protocol === "https:" ? "wss:" : "ws:";
ws.pathname = ws.pathname.replace(/\/$/, "") + "/ws";
export const socketUrl = import.meta.env.VITE_WS_URL || ws.href;

export function errorMessage(err: unknown): string {
  if (err instanceof Error && err.message) return err.message;
  return String(err).replace(/^Error:\s*/, "");
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(apiBase + path, { ...init, headers });
  } catch (err) {
    if (err instanceof TypeError) {
      throw new Error("Backend unavailable. Check that the Visualec API is running.", { cause: err });
    }
    throw err;
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    const message = Array.isArray(detail) ? detail.map(item => item.msg).join(", ") : detail;
    throw new Error(message || "Request failed (" + response.status + ")");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
