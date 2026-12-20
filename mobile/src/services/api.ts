import { Platform } from "react-native";
import type {
  CategoriesResponse,
  FilterOptionsResponse,
  HealthResponse,
  JobDetail,
  PaginatedJobsResponse,
} from "@/types/job";

export function getDefaultMobileApiUrl(): string {
  if (Platform.OS === "android") {
    return "http://10.0.2.2:8000";
  }
  return "http://127.0.0.1:8000";
}

async function requestJson<T>(baseUrl: string, path: string): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const cleanBase = baseUrl.replace(/\/+$/, "");
    const resp = await fetch(`${cleanBase}${path}`, {
      method: "GET",
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (!resp.ok) {
      throw new Error(`Sunucu hatası (HTTP ${resp.status})`);
    }
    return (await resp.json()) as T;
  } finally {
    clearTimeout(timeout);
  }
}

export async function fetchHealth(baseUrl: string): Promise<HealthResponse> {
  return requestJson<HealthResponse>(baseUrl, "/health");
}

export async function fetchCategories(baseUrl: string): Promise<CategoriesResponse> {
  return requestJson<CategoriesResponse>(baseUrl, "/categories");
}

export async function fetchFilters(baseUrl: string): Promise<FilterOptionsResponse> {
  return requestJson<FilterOptionsResponse>(baseUrl, "/filters");
}

export interface FetchJobsArgs {
  baseUrl: string;
  tab: "active" | "expired";
  department?: string;
  city?: string;
  includeNationwide?: boolean;
  workModel?: string;
  jobType?: string;
  candidate_level?: string;
  platform?: string;
  sort?: string;
  days?: number;
  q?: string;
  page?: number;
  limit?: number;
}

export async function fetchJobs(args: FetchJobsArgs): Promise<PaginatedJobsResponse> {
  const params = new URLSearchParams();
  if (args.department) params.set("department", args.department);
  if (args.city?.trim()) params.set("city", args.city.trim());
  params.set("include_nationwide", String(args.includeNationwide ?? true));
  if (args.workModel) params.set("work_model", args.workModel);
  if (args.jobType) params.set("job_type", args.jobType);
  if (args.candidate_level?.trim()) {
    params.set("candidate_level", args.candidate_level.trim());
  }
  if (args.platform) params.set("platform", args.platform);
  if (args.sort) params.set("sort", args.sort);
  if (args.tab === "expired" && typeof args.days === "number") {
    params.set("days", String(args.days));
  }
  if (args.q?.trim()) params.set("q", args.q.trim());
  params.set("page", String(args.page ?? 1));
  params.set("limit", String(args.limit ?? 20));

  const endpoint = args.tab === "expired" ? "/jobs/expired" : "/jobs";
  return requestJson<PaginatedJobsResponse>(args.baseUrl, `${endpoint}?${params.toString()}`);
}

export async function fetchJobDetail(baseUrl: string, id: number): Promise<JobDetail> {
  return requestJson<JobDetail>(baseUrl, `/jobs/${encodeURIComponent(String(id))}`);
}
