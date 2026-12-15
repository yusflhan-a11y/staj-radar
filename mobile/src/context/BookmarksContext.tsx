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
  appliedMap: Record<number, SavedJobEntry>;
  appliedList: SavedJobEntry[];
  notesMap: Record<number, string>;
  hiddenMap: Record<number, true>;
  toggleSave: (job: JobSummary) => void;
  toggleApplied: (job: JobSummary) => void;
  setStatus: (job: JobSummary, status: ApplicationStatus) => void;
  removeSaved: (jobId: number) => void;
  setJobNote: (jobId: number, note: string) => void;
  hideJob: (jobId: number) => void;
  unhideJob: (jobId: number) => void;
  clearHiddenJobs: () => void;
  refreshSavedJobs: (apiUrl: string) => Promise<void>;
  refreshAppliedJobs: (apiUrl: string) => Promise<void>;
}

const STORAGE_KEY = "staj-radar-mobile-bookmarks";
const APPLIED_STORAGE_KEY = "staj-radar-mobile-applied";
const NOTES_STORAGE_KEY = "staj-radar-mobile-notes";
const HIDDEN_STORAGE_KEY = "staj-radar-mobile-hidden";

const BookmarksContext = createContext<BookmarksContextValue | null>(null);

export function BookmarksProvider({ children }: { children: React.ReactNode }) {
  const [savedMap, setSavedMap] = useState<Record<number, SavedJobEntry>>({});
  const savedMapRef = useRef<Record<number, SavedJobEntry>>({});
  savedMapRef.current = savedMap;

  const [appliedMap, setAppliedMap] = useState<Record<number, SavedJobEntry>>({});
  const appliedMapRef = useRef<Record<number, SavedJobEntry>>({});
  appliedMapRef.current = appliedMap;

  const [notesMap, setNotesMap] = useState<Record<number, string>>({});
  const notesMapRef = useRef<Record<number, string>>({});
  notesMapRef.current = notesMap;

  const [hiddenMap, setHiddenMap] = useState<Record<number, true>>({});
  const hiddenMapRef = useRef<Record<number, true>>({});
  hiddenMapRef.current = hiddenMap;

  useEffect(() => {
    Promise.all([
      AsyncStorage.getItem(STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(APPLIED_STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(NOTES_STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(HIDDEN_STORAGE_KEY).catch(() => null),
    ]).then(([rawSaved, rawApplied, rawNotes, rawHidden]) => {
      let parsedSaved: Record<number, SavedJobEntry> = {};
      if (rawSaved) {
        try {
          parsedSaved = JSON.parse(rawSaved) as Record<number, SavedJobEntry>;
          setSavedMap(parsedSaved);
        } catch {
          // Ignore malformed cache
        }
      }

      if (rawApplied) {
        try {
          setAppliedMap(JSON.parse(rawApplied) as Record<number, SavedJobEntry>);
        } catch {
          // Ignore malformed cache
        }
      } else {
        const seeded: Record<number, SavedJobEntry> = {};
        for (const [key, entry] of Object.entries(parsedSaved)) {
          if (entry.status === "applied" || entry.status === "interview") {
            seeded[Number(key)] = entry;
          }
        }
        if (Object.keys(seeded).length > 0) {
          setAppliedMap(seeded);
          AsyncStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(seeded)).catch(() => {});
        }
      }

      if (rawNotes) {
        try {
          setNotesMap(JSON.parse(rawNotes) as Record<number, string>);
        } catch {
          // Ignore malformed cache
        }
      }

      if (rawHidden) {
        try {
          setHiddenMap(JSON.parse(rawHidden) as Record<number, true>);
        } catch {
          // Ignore malformed cache
        }
      }
    });
  }, []);

  const persist = useCallback((next: Record<number, SavedJobEntry>) => {
    setSavedMap(next);
    AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const persistApplied = useCallback((next: Record<number, SavedJobEntry>) => {
    setAppliedMap(next);
    AsyncStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(next)).catch(() => {});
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
          status: appliedMapRef.current[job.id]?.status === "interview" ? "interview" : "saved",
          savedAt: new Date().toISOString(),
        };
      }
      persist(next);
    },
    [persist]
  );

  const toggleApplied = useCallback(
    (job: JobSummary) => {
      Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      const nextApplied = { ...appliedMapRef.current };
      if (nextApplied[job.id]) {
        delete nextApplied[job.id];
        persistApplied(nextApplied);
        const existingSaved = savedMapRef.current[job.id];
        if (existingSaved && existingSaved.status !== "saved") {
          persist({
            ...savedMapRef.current,
            [job.id]: { ...existingSaved, status: "saved" },
          });
        }
      } else {
        nextApplied[job.id] = {
          job,
          status: "applied",
          savedAt: new Date().toISOString(),
        };
        persistApplied(nextApplied);
        const existingSaved = savedMapRef.current[job.id];
        if (existingSaved) {
          persist({
            ...savedMapRef.current,
            [job.id]: { ...existingSaved, job, status: "applied" },
          });
        }
      }
    },
    [persist, persistApplied]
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

      if (status === "applied" || status === "interview") {
        persistApplied({
          ...appliedMapRef.current,
          [job.id]: {
            job,
            status,
            savedAt: appliedMapRef.current[job.id]?.savedAt || new Date().toISOString(),
          },
        });
      } else if (appliedMapRef.current[job.id]) {
        const nextApplied = { ...appliedMapRef.current };
        delete nextApplied[job.id];
        persistApplied(nextApplied);
      }
    },
    [persist, persistApplied]
  );

  const removeSaved = useCallback(
    (jobId: number) => {
      const next = { ...savedMapRef.current };
      delete next[jobId];
      persist(next);
    },
    [persist]
  );

  const setJobNote = useCallback((jobId: number, note: string) => {
    const next = { ...notesMapRef.current };
    if (note.trim() === "") {
      delete next[jobId];
    } else {
      next[jobId] = note;
    }
    notesMapRef.current = next;
    setNotesMap(next);
    AsyncStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const persistHidden = useCallback((next: Record<number, true>) => {
    hiddenMapRef.current = next;
    setHiddenMap(next);
    AsyncStorage.setItem(HIDDEN_STORAGE_KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const hideJob = useCallback(
    (jobId: number) => {
      Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      persistHidden({ ...hiddenMapRef.current, [jobId]: true });
    },
    [persistHidden]
  );

  const unhideJob = useCallback(
    (jobId: number) => {
      const next = { ...hiddenMapRef.current };
      delete next[jobId];
      persistHidden(next);
    },
    [persistHidden]
  );

  const clearHiddenJobs = useCallback(() => {
    persistHidden({});
  }, [persistHidden]);

  const refreshMapFromApi = useCallback(
    async (
      apiUrl: string,
      mapRef: React.MutableRefObject<Record<number, SavedJobEntry>>,
      setter: React.Dispatch<React.SetStateAction<Record<number, SavedJobEntry>>>,
      storageKey: string
    ) => {
      const ids = Object.keys(mapRef.current)
        .map((k) => Number(k))
        .filter((id) => Number.isFinite(id));
      if (ids.length === 0) return;

      const results = await Promise.allSettled(ids.map((id) => fetchJobDetail(apiUrl, id)));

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
            created_at: d.created_at,
          });
        }
      }

      if (updates.size === 0) return;

      setter((prev) => {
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
        AsyncStorage.setItem(storageKey, JSON.stringify(next)).catch(() => {});
        return next;
      });
    },
    []
  );

  const refreshSavedJobs = useCallback(
    (apiUrl: string) => refreshMapFromApi(apiUrl, savedMapRef, setSavedMap, STORAGE_KEY),
    [refreshMapFromApi]
  );

  const refreshAppliedJobs = useCallback(
    (apiUrl: string) =>
      refreshMapFromApi(apiUrl, appliedMapRef, setAppliedMap, APPLIED_STORAGE_KEY),
    [refreshMapFromApi]
  );

  const savedList = useMemo(
    () =>
      Object.values(savedMap).sort(
        (a, b) => new Date(b.savedAt).getTime() - new Date(a.savedAt).getTime()
      ),
    [savedMap]
  );

  const appliedList = useMemo(
    () =>
      Object.values(appliedMap).sort(
        (a, b) => new Date(b.savedAt).getTime() - new Date(a.savedAt).getTime()
      ),
    [appliedMap]
  );

  const value = useMemo(
    () => ({
      savedMap,
      savedList,
      appliedMap,
      appliedList,
      notesMap,
      hiddenMap,
      toggleSave,
      toggleApplied,
      setStatus,
      removeSaved,
      setJobNote,
      hideJob,
      unhideJob,
      clearHiddenJobs,
      refreshSavedJobs,
      refreshAppliedJobs,
    }),
    [
      savedMap,
      savedList,
      appliedMap,
      appliedList,
      notesMap,
      hiddenMap,
      toggleSave,
      toggleApplied,
      setStatus,
      removeSaved,
      setJobNote,
      hideJob,
      unhideJob,
      clearHiddenJobs,
      refreshSavedJobs,
      refreshAppliedJobs,
    ]
  );

  return <BookmarksContext.Provider value={value}>{children}</BookmarksContext.Provider>;
}

export function useBookmarks(): BookmarksContextValue {
  const ctx = useContext(BookmarksContext);
  if (!ctx) throw new Error("useBookmarks must be used inside BookmarksProvider");
  return ctx;
}
