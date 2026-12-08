export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, message: string, code = "ERROR") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getCookie(name: string): string {
  const prefix = name + "=";
  for (const raw of document.cookie.split(";")) {
    const part = raw.trim();
    if (part.startsWith(prefix)) {
      return decodeURIComponent(part.slice(prefix.length));
    }
  }
  return "";
}

export function getCsrfToken(): string {
  return getCookie("keyra_v3_csrf");
}

export function formatRM(value: number | null | undefined): string {
  const num = Number(value ?? 0);
  return (
    "RM " +
    num.toLocaleString("en-MY", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
  );
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);

  if (!headers.has("Content-Type") && !(init.body instanceof FormData) && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCookie("keyra_v3_csrf");
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(path, {
    ...init,
    credentials: "same-origin",
    headers,
  });

  const text = await res.text();
  let data: Record<string, unknown> = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    let msg = "Request failed";
    let code = "ERROR";
    const detail = data.detail;
    if (typeof detail === "string") {
      msg = detail;
    } else if (detail && typeof detail === "object") {
      const obj = detail as Record<string, unknown>;
      msg = String(obj.detail || msg);
      code = String(obj.code || code);
    }
    if (typeof data.code === "string") {
      code = data.code;
    }
    throw new ApiError(res.status, msg, code);
  }

  return data as T;
}
