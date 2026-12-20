import type { SavedJobEntry } from "@/types/job";

export const GRADE_LEVEL_OPTIONS = [
  "Hazırlık",
  "1. Sınıf",
  "2. Sınıf",
  "3. Sınıf",
  "4. Sınıf",
  "Yüksek Lisans / Doktora",
  "Yeni Mezun",
] as const;

export type GradeLevelOption = (typeof GRADE_LEVEL_OPTIONS)[number];

export function isValidTurkishPhone(raw: string): boolean {
  const cleaned = raw.trim().replace(/[\s\-().]/g, "");
  if (!/^\+?\d+$/.test(cleaned)) {
    return false;
  }
  if (cleaned.startsWith("+")) {
    return /^\+905\d{9}$/.test(cleaned);
  }
  if (cleaned.length === 10) {
    return /^5\d{9}$/.test(cleaned);
  }
  if (cleaned.length === 11) {
    return /^05\d{9}$/.test(cleaned);
  }
  if (cleaned.length === 12) {
    return /^905\d{9}$/.test(cleaned);
  }
  return false;
}

export interface AuthUser {
  id: number;
  email: string;
  display_name: string | null;
  phone?: string | null;
  university?: string | null;
  department?: string | null;
  grade_level?: string | null;
  city?: string | null;
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: AuthUser;
}

export interface UserSyncPayload {
  saved: Record<string, SavedJobEntry>;
  applied: Record<string, SavedJobEntry>;
  notes: Record<string, string>;
  hidden: Record<string, true>;
  filters: Record<string, unknown>;
}

export interface UserSyncResponse extends UserSyncPayload {
  updated_at: string | null;
}

export interface RegisterParams {
  display_name: string;
  email: string;
  phone: string;
  university: string;
  department: string;
  grade_level: string;
  city: string;
  password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export class AuthApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AuthApiError";
    this.status = status;
  }
}

const REQUEST_TIMEOUT_MS = 8000;

function extractErrorDetail(bodyText: string, status: number): string {
  const trimmed = bodyText.trim();
  if (trimmed) {
    try {
      const parsed = JSON.parse(trimmed) as { detail?: unknown };
      if (typeof parsed.detail === "string" && parsed.detail.trim()) {
        return parsed.detail.trim();
      }
      if (Array.isArray(parsed.detail) && parsed.detail.length > 0) {
        const first = parsed.detail[0] as { msg?: unknown };
        if (typeof first?.msg === "string" && first.msg.trim()) {
          return first.msg.trim();
        }
      }
    } catch {
      return trimmed;
    }
  }
  return `Sunucu hatası (HTTP ${status})`;
}

async function requestAuthJson<T>(
  baseUrl: string,
  path: string,
  options: {
    method: "GET" | "POST" | "PUT";
    body?: unknown;
    token?: string;
  }
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const cleanBase = baseUrl.replace(/\/+$/, "");
    const headers: Record<string, string> = {
      Accept: "application/json",
    };
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (options.token) {
      headers.Authorization = `Bearer ${options.token}`;
    }

    const resp = await fetch(`${cleanBase}${path}`, {
      method: options.method,
      signal: controller.signal,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });

    if (!resp.ok) {
      const text = await resp.text().catch(() => "");
      throw new AuthApiError(extractErrorDetail(text, resp.status), resp.status);
    }

    return (await resp.json()) as T;
  } catch (err) {
    if (err instanceof AuthApiError) {
      throw err;
    }
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error("İstek zaman aşımına uğradı. Lütfen bağlantınızı kontrol edin.");
    }
    throw err;
  } finally {
    clearTimeout(timeout);
  }
}

export async function registerAccount(
  baseUrl: string,
  payload: RegisterParams
): Promise<AuthResponse> {
  const body: RegisterParams = {
    display_name: payload.display_name.trim(),
    email: payload.email.trim(),
    phone: payload.phone.trim(),
    university: payload.university.trim(),
    department: payload.department.trim(),
    grade_level: payload.grade_level.trim(),
    city: payload.city.trim(),
    password: payload.password,
  };
  return requestAuthJson<AuthResponse>(baseUrl, "/auth/register", {
    method: "POST",
    body,
  });
}

export async function loginAccount(
  baseUrl: string,
  payload: LoginPayload
): Promise<AuthResponse> {
  return requestAuthJson<AuthResponse>(baseUrl, "/auth/login", {
    method: "POST",
    body: {
      email: payload.email.trim(),
      password: payload.password,
    },
  });
}

export async function fetchCurrentUser(baseUrl: string, token: string): Promise<AuthUser> {
  return requestAuthJson<AuthUser>(baseUrl, "/auth/me", {
    method: "GET",
    token,
  });
}

export async function logoutAccount(
  baseUrl: string,
  token: string
): Promise<{ ok: boolean }> {
  return requestAuthJson<{ ok: boolean }>(baseUrl, "/auth/logout", {
    method: "POST",
    token,
  });
}

export async function fetchSyncedState(
  baseUrl: string,
  token: string
): Promise<UserSyncResponse> {
  return requestAuthJson<UserSyncResponse>(baseUrl, "/auth/sync", {
    method: "GET",
    token,
  });
}

export async function pushSyncedState(
  baseUrl: string,
  token: string,
  payload: UserSyncPayload
): Promise<UserSyncResponse> {
  return requestAuthJson<UserSyncResponse>(baseUrl, "/auth/sync", {
    method: "PUT",
    token,
    body: payload,
  });
}

export async function mergeSyncedState(
  baseUrl: string,
  token: string,
  payload: UserSyncPayload
): Promise<UserSyncResponse> {
  return requestAuthJson<UserSyncResponse>(baseUrl, "/auth/sync/merge", {
    method: "POST",
    token,
    body: payload,
  });
}
