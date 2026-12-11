export interface AlternateSource {
  platform: string;
  url: string;
}

export interface JobSummary {
  id: number;
  title: string;
  company_name: string;
  company_logo_url: string | null;
  job_url: string;
  location: string | null;
  work_model: string | null;
  job_type: string | null;
  short_summary: string | null;
  published_at: string | null;
  application_deadline: string | null;
  department_category: string | null;
  source_platform: string;
  alternate_sources?: AlternateSource[];
  is_active: boolean;
  expired_at: string | null;
  scraped_at: string;
}

export interface JobDetail extends JobSummary {
  full_description: string | null;
  source_department: string | null;
}

export interface PaginatedJobsResponse {
  total: number;
  page: number;
  limit: number;
  total_pages: number;
  has_next: boolean;
  items: JobSummary[];
}

export interface CategoryItem {
  name: string;
  count: number;
}

export interface CategoriesResponse {
  total_active_jobs: number;
  categories: CategoryItem[];
}

export interface FilterOptionsResponse {
  platforms: CategoryItem[];
  cities: string[];
  work_models: string[];
  job_types: string[];
  sort_options: string[];
}

export interface HealthResponse {
  status: string;
  app_name: string;
  active_jobs: number;
  expired_jobs: number;
  total_jobs: number;
}

export type ApplicationStatus = "saved" | "applied" | "interview";

export interface SavedJobEntry {
  job: JobSummary;
  status: ApplicationStatus;
  savedAt: string;
}

export interface FilterState {
  department: string;
  city: string;
  includeNationwide: boolean;
  workModel: string;
  jobType: string;
  platform: string;
  sort: string;
  days: number;
  q: string;
}
