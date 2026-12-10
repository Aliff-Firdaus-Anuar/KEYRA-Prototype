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

const DMY_DATE: Intl.DateTimeFormatOptions = { day: "2-digit", month: "2-digit", year: "numeric" };
const DMY_DATETIME: Intl.DateTimeFormatOptions = {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
};

function toDate(value: string | number | Date | null | undefined): Date | null {
  if (value === null || value === undefined || value === "") return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  if (typeof value === "number") {
    if (!Number.isFinite(value) || value <= 0) return null;
    // Epoch seconds (< 1e11) vs milliseconds
    return new Date(value < 1e11 ? value * 1000 : value);
  }
  const isoDay = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value.trim());
  if (isoDay) {
    return new Date(Date.UTC(Number(isoDay[1]), Number(isoDay[2]) - 1, Number(isoDay[3]), 12));
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/** Display date as DD/MM/YYYY (Malaysian calendar order) everywhere in the UI. */
export function formatDateDMY(value: string | number | Date | null | undefined): string {
  const d = toDate(value);
  return d ? d.toLocaleDateString("en-GB", DMY_DATE) : "—";
}

/** Display date-time as DD/MM/YYYY, HH:MM:SS (24-hour). */
export function formatDateTimeDMY(value: string | number | Date | null | undefined): string {
  const d = toDate(value);
  return d ? d.toLocaleString("en-GB", DMY_DATETIME) : "—";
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
