import type { JobDetail, JobSummary, SavedJobEntry } from "../types/job";
import { ACTIVE_SORT_OPTIONS, EXPIRED_SORT_OPTIONS } from "./sampleData";

export interface JobFilterCriteria {
  department?: string;
  city?: string;
  includeNationwide?: boolean;
  workModel?: string;
  jobType?: string;
  candidateLevel?: string;
  platform?: string;
  search?: string;
  sort?: string;
  days?: number;
  nowMs?: number;
  savedAtById?: Record<number, string>;
}

export function mapSortForTab(
  currentSort: string,
  nextTab: "active" | "expired" | "saved" | "applied"
): string {
  if (nextTab === "expired") {
    if (!currentSort || currentSort === "newest") return "expired_desc";
    return EXPIRED_SORT_OPTIONS.includes(currentSort) ? currentSort : "expired_desc";
  }
  if (!currentSort || currentSort === "expired_desc") return "newest";
  return ACTIVE_SORT_OPTIONS.includes(currentSort) ? currentSort : "newest";
}

export function getSortOptionsForTab(
  tab: "active" | "expired" | "saved" | "applied",
  apiSortOptions?: string[]
): string[] {
  if (tab === "expired") {
    return EXPIRED_SORT_OPTIONS;
  }
  if (apiSortOptions && apiSortOptions.length > 0) {
    return apiSortOptions;
  }
  return ACTIVE_SORT_OPTIONS;
}

export function getJobPlatforms(job: Pick<JobSummary, "source_platform" | "alternate_sources">): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  if (job.source_platform?.trim()) {
    const p = job.source_platform.trim();
    seen.add(p);
    out.push(p);
  }
  for (const alt of job.alternate_sources ?? []) {
    const p = alt?.platform?.trim();
    if (p && !seen.has(p)) {
      seen.add(p);
      out.push(p);
    }
  }
  return out;
}

export function parseTurkishDateMs(dateStr: string | null | undefined): number | null {
  if (!dateStr || dateStr === "Bilinmiyor") return null;
  const match = dateStr.trim().match(/^(\d{2})\.(\d{2})\.(\d{4})$/);
  if (!match) return null;
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const ts = Date.UTC(year, month - 1, day);
  return Number.isNaN(ts) ? null : ts;
}

function matchesCityToken(location: string | null | undefined, city: string): boolean {
  const loc = (location || "").toLocaleLowerCase("tr-TR").trim();
  const needle = city.toLocaleLowerCase("tr-TR").trim();
  if (!loc || !needle) return false;
  const padded = `, ${loc}, `;
  return (
    padded.includes(`, ${needle}, `) ||
    padded.includes(`, ${needle} (+`) ||
    padded.includes(`, ${needle} `)
  );
}

export function filterAndSortJobs<T extends JobSummary>(
  jobs: readonly T[],
  criteria: JobFilterCriteria
): T[] {
  const {
    department = "",
    city = "",
    includeNationwide = true,
    workModel = "",
    jobType = "",
    candidateLevel = "",
    platform = "",
    search = "",
    sort = "newest",
    days,
    nowMs = Date.now(),
    savedAtById,
  } = criteria;

  let filtered = [...jobs];

  if (typeof days === "number" && days > 0) {
    const cutoff = nowMs - days * 24 * 60 * 60 * 1000;
    filtered = filtered.filter((j) => {
      if (!j.expired_at) return true;
      const expMs = Date.parse(j.expired_at);
      return Number.isNaN(expMs) || expMs >= cutoff;
    });
  }

  if (department) {
    filtered = filtered.filter((j) => j.department_category === department);
  }

  if (city.trim()) {
    const trimmedCity = city.trim();
    filtered = filtered.filter((j) => {
      const locLower = (j.location || "").toLocaleLowerCase("tr-TR");
      return (
        matchesCityToken(j.location, trimmedCity) ||
        (includeNationwide && locLower === "tüm türkiye")
      );
    });
  }

  if (workModel) {
    const wmLower = workModel.toLocaleLowerCase("tr-TR");
    filtered = filtered.filter((j) =>
      (j.work_model || "").toLocaleLowerCase("tr-TR").includes(wmLower)
    );
  }

  if (jobType) {
    const jtLower = jobType.toLocaleLowerCase("tr-TR");
    filtered = filtered.filter((j) =>
      (j.job_type || "").toLocaleLowerCase("tr-TR").includes(jtLower)
    );
  }

  if (candidateLevel) {
    filtered = filtered.filter((j) => j.candidate_level === candidateLevel);
  }

  if (platform) {
    const platLower = platform.toLocaleLowerCase("tr-TR");
    filtered = filtered.filter((j) =>
      getJobPlatforms(j).some((p) => p.toLocaleLowerCase("tr-TR") === platLower)
    );
  }

  if (search.trim()) {
    const q = search.trim().toLocaleLowerCase("tr-TR");
    filtered = filtered.filter(
      (j) =>
        j.title.toLocaleLowerCase("tr-TR").includes(q) ||
        j.company_name.toLocaleLowerCase("tr-TR").includes(q) ||
        (j.short_summary || "").toLocaleLowerCase("tr-TR").includes(q)
    );
  }

  filtered.sort((a, b) => {
    if (sort === "company_asc") {
      const cmp = a.company_name.localeCompare(b.company_name, "tr-TR", {
        sensitivity: "base",
      });
      return cmp !== 0 ? cmp : b.id - a.id;
    }

    if (sort === "deadline_asc" || sort === "deadline_desc") {
      const aMs = parseTurkishDateMs(a.application_deadline);
      const bMs = parseTurkishDateMs(b.application_deadline);
      if (aMs === null && bMs === null) return b.id - a.id;
      if (aMs === null) return 1;
      if (bMs === null) return -1;
      if (aMs !== bMs) {
        return sort === "deadline_asc" ? aMs - bMs : bMs - aMs;
      }
      return b.id - a.id;
    }

    if (sort === "expired_desc") {
      const aExp = a.expired_at ? Date.parse(a.expired_at) : 0;
      const bExp = b.expired_at ? Date.parse(b.expired_at) : 0;
      if (aExp !== bExp) return bExp - aExp;
      return b.id - a.id;
    }

    // "newest"
    if (savedAtById) {
      const aSaved = Date.parse(savedAtById[a.id] || "") || 0;
      const bSaved = Date.parse(savedAtById[b.id] || "") || 0;
      if (aSaved !== bSaved) return bSaved - aSaved;
    } else if (a.is_active !== b.is_active) {
      return a.is_active ? -1 : 1;
    }
    const aScraped = Date.parse(a.scraped_at || "") || 0;
    const bScraped = Date.parse(b.scraped_at || "") || 0;
    if (aScraped !== bScraped) return bScraped - aScraped;
    return b.id - a.id;
  });

  return filtered;
}

export function mergeRefreshedSavedMap(
  prev: Record<number, SavedJobEntry>,
  results: PromiseSettledResult<JobDetail>[]
): Record<number, SavedJobEntry> {
  let changed = false;
  const next: Record<number, SavedJobEntry> = { ...prev };

  for (const res of results) {
    if (res.status !== "fulfilled") continue;
    const fresh = res.value;
    const existing = next[fresh.id];
    if (!existing) continue;
    const updatedJob: JobSummary = {
      ...existing.job,
      title: fresh.title,
      company_name: fresh.company_name,
      company_logo_url: fresh.company_logo_url,
      job_url: fresh.job_url,
      location: fresh.location,
      work_model: fresh.work_model,
      job_type: fresh.job_type,
      candidate_level: fresh.candidate_level,
      short_summary: fresh.short_summary,
      published_at: fresh.published_at,
      application_deadline: fresh.application_deadline,
      department_category: fresh.department_category,
      source_platform: fresh.source_platform,
      alternate_sources: fresh.alternate_sources ?? [],
      is_active: fresh.is_active,
      expired_at: fresh.expired_at,
      scraped_at: fresh.scraped_at,
    };
    next[fresh.id] = {
      ...existing,
      job: updatedJob,
    };
    changed = true;
  }

  return changed ? next : prev;
}
