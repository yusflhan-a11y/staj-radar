import type {
  CategoriesResponse,
  FilterOptionsResponse,
  HealthResponse,
  JobDetail,
  PaginatedJobsResponse,
} from "../types/job";

const STORAGE_KEY = "staj-radar-api-url";

export function getDefaultApiUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://127.0.0.1:8000";
}

export function getApiBaseUrl(): string {
  if (typeof window === "undefined") return getDefaultApiUrl();
  try {
    const saved = localStorage.getItem(STORAGE_KEY)?.trim();
    if (saved) return saved.replace(/\/+$/, "");
  } catch {
    // Ignore storage error
  }
  return getDefaultApiUrl();
}

export function setApiBaseUrl(url: string): void {
  if (typeof window === "undefined") return;
  try {
    const cleaned = url.trim().replace(/\/+$/, "");
    if (!cleaned) {
      localStorage.removeItem(STORAGE_KEY);
    } else {
      localStorage.setItem(STORAGE_KEY, cleaned);
    }
  } catch {
    // Ignore storage error
  }
}

export function safeHttpUrl(url: string | null | undefined): string {
  if (!url) return "#";
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {
    return "#";
  }
  return "#";
}

async function requestJson<T>(path: string, baseUrl = getApiBaseUrl()): Promise<T> {
  const normalizedBase = baseUrl.trim().replace(/\/+$/, "");
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 7000);
  try {
    const resp = await fetch(`${normalizedBase}${path}`, {
      method: "GET",
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (!resp.ok) {
      throw new Error(`Sunucu hatası (HTTP ${resp.status})`);
    }
    return (await resp.json()) as T;
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function fetchHealth(baseUrl?: string): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", baseUrl);
}

export async function fetchCategories(baseUrl?: string): Promise<CategoriesResponse> {
  return requestJson<CategoriesResponse>("/categories", baseUrl);
}

export async function fetchFilters(baseUrl?: string): Promise<FilterOptionsResponse> {
  return requestJson<FilterOptionsResponse>("/filters", baseUrl);
}

export interface JobsQuery {
  tab: "active" | "expired";
  department?: string;
  city?: string;
  include_nationwide?: boolean;
  work_model?: string;
  job_type?: string;
  candidate_level?: string;
  q?: string;
  platform?: string;
  sort?: string;
  days?: number;
  page?: number;
  limit?: number;
}

export async function fetchJobs(query: JobsQuery, baseUrl?: string): Promise<PaginatedJobsResponse> {
  const params = new URLSearchParams();
  if (query.department) params.set("department", query.department);
  if (query.city?.trim()) params.set("city", query.city.trim());
  params.set("include_nationwide", String(query.include_nationwide ?? true));
  if (query.work_model) params.set("work_model", query.work_model);
  if (query.job_type) params.set("job_type", query.job_type);
  if (query.candidate_level?.trim()) params.set("candidate_level", query.candidate_level.trim());
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.platform?.trim()) params.set("platform", query.platform.trim());
  if (query.sort?.trim()) params.set("sort", query.sort.trim());
  if (query.tab === "expired" && typeof query.days === "number") {
    params.set("days", String(query.days));
  }
  params.set("page", String(query.page ?? 1));
  params.set("limit", String(query.limit ?? 18));

  const endpoint = query.tab === "expired" ? "/jobs/expired" : "/jobs";
  return requestJson<PaginatedJobsResponse>(`${endpoint}?${params.toString()}`, baseUrl);
}

export async function fetchJobDetail(jobId: number, baseUrl?: string): Promise<JobDetail> {
  return requestJson<JobDetail>(`/jobs/${encodeURIComponent(String(jobId))}`, baseUrl);
}
