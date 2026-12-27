"use client";

export interface AegisConnectionConfig {
  baseUrl: string;
  apiKey: string;
}

const STORAGE_KEY = "aegis_connection_config";
const DEFAULT_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

export function getConnectionConfig(): AegisConnectionConfig {
  if (typeof window === "undefined") {
    return { baseUrl: DEFAULT_BASE_URL, apiKey: "" };
  }
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return { baseUrl: DEFAULT_BASE_URL, apiKey: "" };
    const parsed = JSON.parse(raw) as Partial<AegisConnectionConfig>;
    return {
      baseUrl: (parsed.baseUrl || DEFAULT_BASE_URL).replace(/\/+$/, ""),
      apiKey: parsed.apiKey || "",
    };
  } catch {
    return { baseUrl: DEFAULT_BASE_URL, apiKey: "" };
  }
}

export function setConnectionConfig(cfg: AegisConnectionConfig): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      baseUrl: cfg.baseUrl.replace(/\/+$/, ""),
      apiKey: cfg.apiKey.trim(),
    }),
  );
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const { baseUrl, apiKey } = getConnectionConfig();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (apiKey && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${apiKey}`);
  }

  const res = await fetch(`${baseUrl}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let code = `http_${res.status}`;
    let message = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.error?.code) code = errBody.error.code;
      if (errBody?.error?.message) message = errBody.error.message;
    } catch {
      // keep safe generic message
    }
    throw new ApiError(res.status, code, message);
  }

  return (await res.json()) as T;
}

export async function apiRequestText(path: string): Promise<string> {
  const { baseUrl } = getConnectionConfig();
  const res = await fetch(`${baseUrl}${path}`, { cache: "no-store" });
  if (!res.ok) throw new ApiError(res.status, `http_${res.status}`, "Failed to fetch metrics");
  return res.text();
}
