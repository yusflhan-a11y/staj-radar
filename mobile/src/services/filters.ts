import {
  ACTIVE_SORT_OPTIONS,
  EXPIRED_SORT_OPTIONS,
} from "@/services/sampleData";
import { getJobPlatforms } from "@/services/url";
import type { FilterState, JobSummary } from "@/types/job";

export const EXPIRED_DAYS_OPTIONS = [7, 14, 30] as const;

export const SORT_LABELS: Record<string, string> = {
  newest: "En Yeni",
  expired_desc: "En Son Kapanan",
  deadline_asc: "Son Başvuru (Yakın)",
  deadline_desc: "Son Başvuru (Uzak)",
  company_asc: "Şirket (A-Z)",
};

export function getDefaultSortForTab(tab: "active" | "expired"): string {
  return tab === "expired" ? "expired_desc" : "newest";
}

export function mapSortForTab(
  currentSort: string,
  targetTab: "active" | "expired"
): string {
  if (targetTab === "expired") {
    if (!currentSort || currentSort === "newest") return "expired_desc";
    return EXPIRED_SORT_OPTIONS.includes(
      currentSort as (typeof EXPIRED_SORT_OPTIONS)[number]
    )
      ? currentSort
      : "expired_desc";
  }
  if (!currentSort || currentSort === "expired_desc") return "newest";
  return ACTIVE_SORT_OPTIONS.includes(
    currentSort as (typeof ACTIVE_SORT_OPTIONS)[number]
  )
    ? currentSort
    : "newest";
}

export function getSortOptionsForTab(
  tab: "active" | "expired",
  apiSortOptions?: string[]
): string[] {
  if (tab === "expired") {
    return [...EXPIRED_SORT_OPTIONS];
  }
  if (apiSortOptions && apiSortOptions.length > 0) {
    const filtered = apiSortOptions.filter((opt) => opt !== "expired_desc");
    if (filtered.length > 0) return filtered;
  }
  return [...ACTIVE_SORT_OPTIONS];
}

export function createInitialFilters(tab: "active" | "expired" = "active"): FilterState {
  return {
    department: "",
    city: "",
    includeNationwide: true,
    workModel: "",
    jobType: "",
    candidateLevel: "",
    platform: "",
    sort: getDefaultSortForTab(tab),
    days: 30,
    q: "",
  };
}

export function countActiveFilters(
  filters: FilterState,
  tab: "active" | "expired"
): number {
  let count = 0;
  if (filters.city.trim()) count += 1;
  if (filters.workModel) count += 1;
  if (filters.jobType) count += 1;
  if (filters.candidateLevel) count += 1;
  if (filters.platform) count += 1;
  if (filters.sort && filters.sort !== getDefaultSortForTab(tab)) count += 1;
  if (tab === "expired" && filters.days !== 30) count += 1;
  return count;
}

export function parseDeadlineTimestamp(raw?: string | null): number | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  const ddmmyyyy = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(trimmed);
  if (ddmmyyyy) {
    const day = Number(ddmmyyyy[1]);
    const month = Number(ddmmyyyy[2]);
    const year = Number(ddmmyyyy[3]);
    const ts = Date.UTC(year, month - 1, day);
    return Number.isFinite(ts) ? ts : null;
  }
  const parsed = Date.parse(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

export function filterAndSortPreviewJobs(
  jobs: JobSummary[],
  filters: FilterState,
  tab: "active" | "expired",
  debouncedQ: string,
  referenceTime?: number
): JobSummary[] {
  const isExpired = tab === "expired";
  let list = jobs.filter((j) => (isExpired ? !j.is_active : j.is_active));

  if (isExpired && filters.days > 0) {
    const maxScraped = jobs.reduce((max, j) => {
      const t = Date.parse(j.scraped_at);
      return Number.isFinite(t) && t > max ? t : max;
    }, 0);
    const now = referenceTime ?? (maxScraped > 0 && Date.now() - maxScraped > 30 * 86400_000 ? maxScraped : Date.now());
    const cutoff = now - filters.days * 86400_000;
    list = list.filter((j) => {
      if (!j.expired_at) return true;
      const expTs = Date.parse(j.expired_at);
      return !Number.isFinite(expTs) || expTs >= cutoff;
    });
  }

  if (filters.department) {
    list = list.filter((j) => j.department_category === filters.department);
  }
  if (filters.platform) {
    list = list.filter((j) => getJobPlatforms(j).includes(filters.platform));
  }
  if (filters.city.trim()) {
    const needle = filters.city.trim().toLocaleLowerCase("tr-TR");
    list = list.filter((j) => {
      const loc = (j.location || "").toLocaleLowerCase("tr-TR");
      const tokens = loc
        .split(",")
        .map((part) => part.trim())
        .filter(Boolean);
      const cityMatched = tokens.some(
        (tok) => tok === needle || tok.startsWith(`${needle} `)
      );
      return cityMatched || (filters.includeNationwide && loc.includes("tüm türkiye"));
    });
  }
  if (filters.workModel) {
    const needle = filters.workModel.toLocaleLowerCase("tr-TR");
    list = list.filter((j) =>
      (j.work_model || "").toLocaleLowerCase("tr-TR").includes(needle)
    );
  }
  if (filters.jobType) {
    list = list.filter((j) => j.job_type === filters.jobType);
  }
  if (filters.candidateLevel) {
    list = list.filter((j) => j.candidate_level === filters.candidateLevel);
  }
  if (debouncedQ.trim()) {
    const needle = debouncedQ.trim().toLocaleLowerCase("tr-TR");
    list = list.filter(
      (j) =>
        j.title.toLocaleLowerCase("tr-TR").includes(needle) ||
        j.company_name.toLocaleLowerCase("tr-TR").includes(needle) ||
        (j.short_summary || "").toLocaleLowerCase("tr-TR").includes(needle)
    );
  }

  const sortMode = filters.sort || getDefaultSortForTab(tab);
  const sorted = [...list];
  sorted.sort((a, b) => {
    if (sortMode === "company_asc") {
      const cmp = a.company_name.localeCompare(b.company_name, "tr-TR");
      return cmp !== 0 ? cmp : b.id - a.id;
    }
    if (sortMode === "deadline_asc" || sortMode === "deadline_desc") {
      const da = parseDeadlineTimestamp(a.application_deadline);
      const db = parseDeadlineTimestamp(b.application_deadline);
      if (da === null && db === null) return b.id - a.id;
      if (da === null) return 1;
      if (db === null) return -1;
      const diff = sortMode === "deadline_asc" ? da - db : db - da;
      return diff !== 0 ? diff : b.id - a.id;
    }
    if (sortMode === "expired_desc") {
      const ea = a.expired_at ? Date.parse(a.expired_at) : 0;
      const eb = b.expired_at ? Date.parse(b.expired_at) : 0;
      return eb !== ea ? eb - ea : b.id - a.id;
    }
    // "newest"
    const sa = Date.parse(a.scraped_at) || 0;
    const sb = Date.parse(b.scraped_at) || 0;
    return sb !== sa ? sb - sa : b.id - a.id;
  });

  return sorted;
}
