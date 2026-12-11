import type { JobSummary } from "@/types/job";

export function isSafeHttpUrl(raw?: string | null): boolean {
  if (!raw) return false;
  const trimmed = raw.trim();
  if (!trimmed) return false;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function getJobPlatforms(job: Pick<JobSummary, "source_platform" | "alternate_sources">): string[] {
  const seen = new Set<string>();
  const result: string[] = [];

  const primary = job.source_platform?.trim();
  if (primary) {
    seen.add(primary);
    result.push(primary);
  }

  for (const alt of job.alternate_sources ?? []) {
    const plat = alt?.platform?.trim();
    if (plat && !seen.has(plat)) {
      seen.add(plat);
      result.push(plat);
    }
  }

  return result;
}
