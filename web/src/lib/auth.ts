import type { SavedJobEntry } from "../types/job";
import { getApiBaseUrl } from "./api";

export const AUTH_TOKEN_STORAGE_KEY = "staj-radar-auth-token";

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

const TURKISH_MOBILE_PHONE_RE = /^(?:\+?90|0)?5\d{9}$/;

export function isValidTurkishPhone(raw: string): boolean {
  const normalized = raw.trim().replace(/[\s\-().]/g, "");
  return TURKISH_MOBILE_PHONE_RE.test(normalized);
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

export interface AuthResponse {
  token: string;
  user: AuthUser;
}

export interface UserSyncFilters {
  department?: string;
  city?: string;
  includeNationwide?: boolean;
  workModel?: string;
  jobType?: string;
  candidateLevel?: string;
  platform?: string;
  sort?: string;
}

export interface UserSyncPayload {
  saved: Record<string, SavedJobEntry>;
  applied: Record<string, SavedJobEntry>;
  notes: Record<string, string>;
  hidden: Record<string, true>;
  filters: UserSyncFilters;
}

export interface UserSyncResponse extends UserSyncPayload {
  updated_at: string | null;
}

export class AuthApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AuthApiError";
    this.status = status;
  }
}

export function getStoredAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const token = localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)?.trim();
    return token || null;
  } catch {
    return null;
  }
}

export function setStoredAuthToken(token: string): void {
  if (typeof window === "undefined") return;
  try {
    const cleaned = token.trim();
    if (!cleaned) {
      localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    } else {
      localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, cleaned);
    }
  } catch {
    // Ignore storage error
  }
}

export function clearStoredAuthToken(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage error
  }
}

interface RequestAuthOptions {
  method: "GET" | "POST" | "PUT";
  token?: string;
  body?: unknown;
}

async function parseErrorDetail(resp: Response): Promise<string> {
  const fallback = `Sunucu hatası (HTTP ${resp.status})`;
  try {
    const data = (await resp.json()) as { detail?: unknown } | null;
    if (data && typeof data.detail === "string" && data.detail.trim()) {
      return data.detail.trim();
    }
    if (data && Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: unknown } | undefined;
      if (first && typeof first.msg === "string" && first.msg.trim()) {
        return first.msg.trim();
      }
    }
  } catch {
    // Ignore JSON parse errors and use fallback
  }
  return fallback;
}

async function requestAuthJson<T>(
  path: string,
  options: RequestAuthOptions,
  baseUrl = getApiBaseUrl()
): Promise<T> {
  const normalizedBase = baseUrl.trim().replace(/\/+$/, "");
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 8000);
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  try {
    const resp = await fetch(`${normalizedBase}${path}`, {
      method: options.method,
      signal: controller.signal,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
    if (!resp.ok) {
      const detail = await parseErrorDetail(resp);
      throw new AuthApiError(detail, resp.status);
    }
    return (await resp.json()) as T;
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function registerAccount(
  input: RegisterParams,
  baseUrl?: string
): Promise<AuthResponse> {
  const body: RegisterParams = {
    display_name: input.display_name.trim(),
    email: input.email.trim(),
    phone: input.phone.trim(),
    university: input.university.trim(),
    department: input.department.trim(),
    grade_level: input.grade_level.trim(),
    city: input.city.trim(),
    password: input.password,
  };
  return requestAuthJson<AuthResponse>(
    "/auth/register",
    { method: "POST", body },
    baseUrl
  );
}

export async function loginAccount(
  input: { email: string; password: string },
  baseUrl?: string
): Promise<AuthResponse> {
  return requestAuthJson<AuthResponse>(
    "/auth/login",
    {
      method: "POST",
      body: {
        email: input.email.trim(),
        password: input.password,
      },
    },
    baseUrl
  );
}

export async function fetchCurrentUser(
  token: string,
  baseUrl?: string
): Promise<AuthUser> {
  return requestAuthJson<AuthUser>(
    "/auth/me",
    { method: "GET", token },
    baseUrl
  );
}

export async function logoutAccount(
  token: string,
  baseUrl?: string
): Promise<{ ok: boolean }> {
  return requestAuthJson<{ ok: boolean }>(
    "/auth/logout",
    { method: "POST", token },
    baseUrl
  );
}

export async function fetchSyncedState(
  token: string,
  baseUrl?: string
): Promise<UserSyncResponse> {
  return requestAuthJson<UserSyncResponse>(
    "/auth/sync",
    { method: "GET", token },
    baseUrl
  );
}

export async function pushSyncedState(
  token: string,
  payload: UserSyncPayload,
  baseUrl?: string
): Promise<UserSyncResponse> {
  return requestAuthJson<UserSyncResponse>(
    "/auth/sync",
    { method: "PUT", token, body: payload },
    baseUrl
  );
}

export async function mergeSyncedState(
  token: string,
  payload: UserSyncPayload,
  baseUrl?: string
): Promise<UserSyncResponse> {
  return requestAuthJson<UserSyncResponse>(
    "/auth/sync/merge",
    { method: "POST", token, body: payload },
    baseUrl
  );
}
