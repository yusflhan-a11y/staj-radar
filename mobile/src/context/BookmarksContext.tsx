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
import { useAppConfig } from "@/context/AppConfigContext";
import { useAuth } from "@/context/AuthContext";
import { fetchJobDetail } from "@/services/api";
import {
  fetchSyncedState,
  mergeSyncedState,
  pushSyncedState,
  UserSyncPayload,
  UserSyncResponse,
} from "@/services/auth";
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
  syncNow: () => Promise<void>;
}

const STORAGE_KEY = "staj-radar-mobile-bookmarks";
const APPLIED_STORAGE_KEY = "staj-radar-mobile-applied";
const NOTES_STORAGE_KEY = "staj-radar-mobile-notes";
const HIDDEN_STORAGE_KEY = "staj-radar-mobile-hidden";
const SYNC_DEBOUNCE_MS = 600;

function toStringKeyMap<T>(map: Record<number, T>): Record<string, T> {
  const out: Record<string, T> = {};
  for (const [key, value] of Object.entries(map)) {
    out[String(key)] = value;
  }
  return out;
}

function toNumberKeyMap<T>(map: Record<string, T> | null | undefined): Record<number, T> {
  const out: Record<number, T> = {};
  if (!map || typeof map !== "object") return out;
  for (const [key, value] of Object.entries(map)) {
    const id = Number(key);
    if (Number.isFinite(id)) {
      out[id] = value;
    }
  }
  return out;
}

function sortObjectKeys<T>(map: Record<number, T>): Record<string, T> {
  const out: Record<string, T> = {};
  const keys = Object.keys(map).sort((a, b) => Number(a) - Number(b));
  for (const key of keys) {
    out[key] = map[Number(key)];
  }
  return out;
}

function serializeSyncMaps(
  saved: Record<number, SavedJobEntry>,
  applied: Record<number, SavedJobEntry>,
  notes: Record<number, string>,
  hidden: Record<number, true>
): string {
  return JSON.stringify({
    saved: sortObjectKeys(saved),
    applied: sortObjectKeys(applied),
    notes: sortObjectKeys(notes),
    hidden: sortObjectKeys(hidden),
  });
}

function hasLocalSyncData(
  saved: Record<number, SavedJobEntry>,
  applied: Record<number, SavedJobEntry>,
  notes: Record<number, string>,
  hidden: Record<number, true>
): boolean {
  return (
    Object.keys(saved).length > 0 ||
    Object.keys(applied).length > 0 ||
    Object.keys(notes).length > 0 ||
    Object.keys(hidden).length > 0
  );
}

const BookmarksContext = createContext<BookmarksContextValue | null>(null);

export function BookmarksProvider({ children }: { children: React.ReactNode }) {
  const { apiUrl } = useAppConfig();
  const apiUrlRef = useRef(apiUrl);
  apiUrlRef.current = apiUrl;

  const { token, loading: authLoading, setSyncState } = useAuth();
  const tokenRef = useRef<string | null>(token);
  tokenRef.current = token;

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

  const [localHydrated, setLocalHydrated] = useState(false);
  const lastServerFiltersRef = useRef<Record<string, unknown>>({});
  const prevTokenRef = useRef<string | null | undefined>(undefined);
  const initialSyncDoneRef = useRef(false);
  const lastSyncedSnapshotRef = useRef<string | null>(null);
  const syncTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    Promise.all([
      AsyncStorage.getItem(STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(APPLIED_STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(NOTES_STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(HIDDEN_STORAGE_KEY).catch(() => null),
    ])
      .then(([rawSaved, rawApplied, rawNotes, rawHidden]) => {
        let parsedSaved: Record<number, SavedJobEntry> = {};
        if (rawSaved) {
          try {
            parsedSaved = JSON.parse(rawSaved) as Record<number, SavedJobEntry>;
            savedMapRef.current = parsedSaved;
            setSavedMap(parsedSaved);
          } catch {
            // Ignore malformed cache
          }
        }

        if (rawApplied) {
          try {
            const parsedApplied = JSON.parse(rawApplied) as Record<number, SavedJobEntry>;
            appliedMapRef.current = parsedApplied;
            setAppliedMap(parsedApplied);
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
            appliedMapRef.current = seeded;
            setAppliedMap(seeded);
            AsyncStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(seeded)).catch(() => {});
          }
        }

        if (rawNotes) {
          try {
            const parsedNotes = JSON.parse(rawNotes) as Record<number, string>;
            notesMapRef.current = parsedNotes;
            setNotesMap(parsedNotes);
          } catch {
            // Ignore malformed cache
          }
        }

        if (rawHidden) {
          try {
            const parsedHidden = JSON.parse(rawHidden) as Record<number, true>;
            hiddenMapRef.current = parsedHidden;
            setHiddenMap(parsedHidden);
          } catch {
            // Ignore malformed cache
          }
        }
      })
      .finally(() => {
        setLocalHydrated(true);
      });
  }, []);

  const persist = useCallback((next: Record<number, SavedJobEntry>) => {
    savedMapRef.current = next;
    setSavedMap(next);
    AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const persistApplied = useCallback((next: Record<number, SavedJobEntry>) => {
    appliedMapRef.current = next;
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

  const buildSyncPayload = useCallback((): UserSyncPayload => {
    return {
      saved: toStringKeyMap(savedMapRef.current),
      applied: toStringKeyMap(appliedMapRef.current),
      notes: toStringKeyMap(notesMapRef.current),
      hidden: toStringKeyMap(hiddenMapRef.current),
      filters: lastServerFiltersRef.current,
    };
  }, []);

  const applySyncedState = useCallback((res: UserSyncResponse) => {
    const nextSaved = toNumberKeyMap(res.saved);
    const nextApplied = toNumberKeyMap(res.applied);
    const nextNotes = toNumberKeyMap(res.notes);
    const nextHidden = toNumberKeyMap(res.hidden);

    lastServerFiltersRef.current =
      res.filters && typeof res.filters === "object" ? res.filters : {};
    lastSyncedSnapshotRef.current = serializeSyncMaps(
      nextSaved,
      nextApplied,
      nextNotes,
      nextHidden
    );

    savedMapRef.current = nextSaved;
    appliedMapRef.current = nextApplied;
    notesMapRef.current = nextNotes;
    hiddenMapRef.current = nextHidden;

    setSavedMap(nextSaved);
    setAppliedMap(nextApplied);
    setNotesMap(nextNotes);
    setHiddenMap(nextHidden);

    AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(nextSaved)).catch(() => {});
    AsyncStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(nextApplied)).catch(() => {});
    AsyncStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(nextNotes)).catch(() => {});
    AsyncStorage.setItem(HIDDEN_STORAGE_KEY, JSON.stringify(nextHidden)).catch(() => {});
  }, []);

  const syncNow = useCallback(async () => {
    const activeToken = tokenRef.current;
    if (!activeToken) return;
    if (syncTimerRef.current) {
      clearTimeout(syncTimerRef.current);
      syncTimerRef.current = null;
    }

    setSyncState({ syncing: true, error: null });
    try {
      const merged = await mergeSyncedState(
        apiUrlRef.current,
        activeToken,
        buildSyncPayload()
      );
      if (tokenRef.current !== activeToken) return;
      applySyncedState(merged);
      initialSyncDoneRef.current = true;
      setSyncState({
        syncing: false,
        lastSyncedAt: merged.updated_at ?? new Date().toISOString(),
        error: null,
      });
    } catch (err) {
      if (tokenRef.current !== activeToken) return;
      setSyncState({
        syncing: false,
        error:
          err instanceof Error && err.message.trim()
            ? err.message.trim()
            : "Eşitleme başarısız oldu.",
      });
    }
  }, [applySyncedState, buildSyncPayload, setSyncState]);

  // Initial boot hydration & login/register transition merge
  useEffect(() => {
    if (authLoading || !localHydrated) return;

    const prevToken = prevTokenRef.current;
    if (prevToken === token) return;
    prevTokenRef.current = token;

    if (syncTimerRef.current) {
      clearTimeout(syncTimerRef.current);
      syncTimerRef.current = null;
    }

    if (!token) {
      initialSyncDoneRef.current = false;
      lastSyncedSnapshotRef.current = null;
      return;
    }

    const activeToken = token;
    const isInitialBoot = prevToken === undefined;
    initialSyncDoneRef.current = false;
    setSyncState({ syncing: true, error: null });

    const runSync = async () => {
      try {
        const shouldMerge =
          !isInitialBoot ||
          hasLocalSyncData(
            savedMapRef.current,
            appliedMapRef.current,
            notesMapRef.current,
            hiddenMapRef.current
          );
        const res = shouldMerge
          ? await mergeSyncedState(apiUrlRef.current, activeToken, buildSyncPayload())
          : await fetchSyncedState(apiUrlRef.current, activeToken);

        if (tokenRef.current !== activeToken) return;
        applySyncedState(res);
        initialSyncDoneRef.current = true;
        setSyncState({
          syncing: false,
          lastSyncedAt: res.updated_at ?? new Date().toISOString(),
          error: null,
        });
      } catch (err) {
        if (tokenRef.current !== activeToken) return;
        setSyncState({
          syncing: false,
          error:
            err instanceof Error && err.message.trim()
              ? err.message.trim()
              : "Eşitleme başarısız oldu.",
        });
      }
    };

    runSync();
  }, [authLoading, localHydrated, token, applySyncedState, buildSyncPayload, setSyncState]);

  // Debounced cloud push on local changes
  useEffect(() => {
    if (!token || authLoading || !localHydrated || !initialSyncDoneRef.current) {
      return;
    }

    const snapshot = serializeSyncMaps(savedMap, appliedMap, notesMap, hiddenMap);
    if (snapshot === lastSyncedSnapshotRef.current) {
      return;
    }

    if (syncTimerRef.current) {
      clearTimeout(syncTimerRef.current);
    }

    const activeToken = token;
    const payload = buildSyncPayload();
    syncTimerRef.current = setTimeout(async () => {
      syncTimerRef.current = null;
      if (tokenRef.current !== activeToken) return;
      setSyncState({ syncing: true, error: null });
      try {
        const res = await pushSyncedState(apiUrlRef.current, activeToken, payload);
        if (tokenRef.current !== activeToken) return;
        lastServerFiltersRef.current =
          res.filters && typeof res.filters === "object"
            ? res.filters
            : lastServerFiltersRef.current;
        lastSyncedSnapshotRef.current = snapshot;
        setSyncState({
          syncing: false,
          lastSyncedAt: res.updated_at ?? new Date().toISOString(),
          error: null,
        });
      } catch (err) {
        if (tokenRef.current !== activeToken) return;
        setSyncState({
          syncing: false,
          error:
            err instanceof Error && err.message.trim()
              ? err.message.trim()
              : "Eşitleme başarısız oldu.",
        });
      }
    }, SYNC_DEBOUNCE_MS);
  }, [
    savedMap,
    appliedMap,
    notesMap,
    hiddenMap,
    token,
    authLoading,
    localHydrated,
    buildSyncPayload,
    setSyncState,
  ]);

  useEffect(() => {
    return () => {
      if (syncTimerRef.current) {
        clearTimeout(syncTimerRef.current);
      }
    };
  }, []);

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
      syncNow,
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
      syncNow,
    ]
  );

  return <BookmarksContext.Provider value={value}>{children}</BookmarksContext.Provider>;
}

export function useBookmarks(): BookmarksContextValue {
  const ctx = useContext(BookmarksContext);
  if (!ctx) throw new Error("useBookmarks must be used inside BookmarksProvider");
  return ctx;
}
