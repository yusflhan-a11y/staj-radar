import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Haptics from "expo-haptics";
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { fetchJobDetail } from "@/services/api";
import { ApplicationStatus, JobSummary, SavedJobEntry } from "@/types/job";

interface BookmarksContextValue {
  savedMap: Record<number, SavedJobEntry>;
  savedList: SavedJobEntry[];
  toggleSave: (job: JobSummary) => void;
  setStatus: (job: JobSummary, status: ApplicationStatus) => void;
  removeSaved: (jobId: number) => void;
  refreshSavedJobs: (apiUrl: string) => Promise<void>;
}

const STORAGE_KEY = "staj-radar-mobile-bookmarks";

const BookmarksContext = createContext<BookmarksContextValue | null>(null);

export function BookmarksProvider({ children }: { children: React.ReactNode }) {
  const [savedMap, setSavedMap] = useState<Record<number, SavedJobEntry>>({});
  const savedMapRef = useRef<Record<number, SavedJobEntry>>({});
  savedMapRef.current = savedMap;

  useEffect(() => {
    AsyncStorage.getItem(STORAGE_KEY)
      .then((raw) => {
        if (raw) {
          setSavedMap(JSON.parse(raw) as Record<number, SavedJobEntry>);
        }
      })
      .catch(() => {});
  }, []);

  const persist = useCallback((next: Record<number, SavedJobEntry>) => {
    setSavedMap(next);
    AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const toggleSave = useCallback(
    (job: JobSummary) => {
      Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      const next = { ...savedMapRef.current };
      if (next[job.id]) {
        delete next[job.id];
      } else {
        next[job.id] = {
          job,
          status: "saved",
          savedAt: new Date().toISOString(),
        };
      }
      persist(next);
    },
    [persist]
  );

  const setStatus = useCallback(
    (job: JobSummary, status: ApplicationStatus) => {
      Haptics.selectionAsync().catch(() => {});
      const current = savedMapRef.current;
      const next: Record<number, SavedJobEntry> = {
        ...current,
        [job.id]: {
          job,
          status,
          savedAt: current[job.id]?.savedAt || new Date().toISOString(),
        },
      };
      persist(next);
    },
    [persist]
  );

  const removeSaved = useCallback(
    (jobId: number) => {
      const next = { ...savedMapRef.current };
      delete next[jobId];
      persist(next);
    },
    [persist]
  );

  const refreshSavedJobs = useCallback(async (apiUrl: string) => {
    const ids = Object.keys(savedMapRef.current)
      .map((k) => Number(k))
      .filter((id) => Number.isFinite(id));
    if (ids.length === 0) return;

    const results = await Promise.allSettled(
      ids.map((id) => fetchJobDetail(apiUrl, id))
    );

    const updates = new Map<number, JobSummary>();
    for (const res of results) {
      if (res.status === "fulfilled" && res.value) {
        const d = res.value;
        updates.set(d.id, {
          id: d.id,
          title: d.title,
          company_name: d.company_name,
          company_logo_url: d.company_logo_url,
          job_url: d.job_url,
          location: d.location,
          work_model: d.work_model,
          job_type: d.job_type,
          short_summary: d.short_summary,
          published_at: d.published_at,
          application_deadline: d.application_deadline,
          department_category: d.department_category,
          source_platform: d.source_platform,
          alternate_sources: d.alternate_sources ?? [],
          is_active: d.is_active,
          expired_at: d.expired_at,
          scraped_at: d.scraped_at,
        });
      }
    }

    if (updates.size === 0) return;

    setSavedMap((prev) => {
      let changed = false;
      const next: Record<number, SavedJobEntry> = { ...prev };
      for (const [id, latestJob] of updates.entries()) {
        const existing = prev[id];
        if (!existing) continue;
        next[id] = {
          ...existing,
          job: {
            ...existing.job,
            ...latestJob,
          },
        };
        changed = true;
      }
      if (!changed) return prev;
      AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(next)).catch(() => {});
      return next;
    });
  }, []);

  const savedList = useMemo(
    () =>
      Object.values(savedMap).sort(
        (a, b) => new Date(b.savedAt).getTime() - new Date(a.savedAt).getTime()
      ),
    [savedMap]
  );

  const value = useMemo(
    () => ({
      savedMap,
      savedList,
      toggleSave,
      setStatus,
      removeSaved,
      refreshSavedJobs,
    }),
    [savedMap, savedList, toggleSave, setStatus, removeSaved, refreshSavedJobs]
  );

  return <BookmarksContext.Provider value={value}>{children}</BookmarksContext.Provider>;
}

export function useBookmarks(): BookmarksContextValue {
  const ctx = useContext(BookmarksContext);
  if (!ctx) throw new Error("useBookmarks must be used inside BookmarksProvider");
  return ctx;
}
