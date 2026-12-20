"use client";

import { RefreshCw, Search, Server, SlidersHorizontal, User, X } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";
import { AuthModal, type SyncStatus } from "@/components/app/AuthModal";
import { JobCard } from "@/components/app/JobCard";
import { JobDetailDrawer } from "@/components/app/JobDetailDrawer";
import {
  fetchCategories,
  fetchFilters,
  fetchHealth,
  fetchJobDetail,
  fetchJobs,
  getApiBaseUrl,
  getDefaultApiUrl,
  setApiBaseUrl,
} from "@/lib/api";
import {
  AuthApiError,
  clearStoredAuthToken,
  fetchCurrentUser,
  fetchSyncedState,
  getStoredAuthToken,
  logoutAccount,
  mergeSyncedState,
  pushSyncedState,
  setStoredAuthToken,
  type AuthResponse,
  type AuthUser,
  type UserSyncPayload,
  type UserSyncResponse,
} from "@/lib/auth";
import {
  filterAndSortJobs,
  getSortOptionsForTab,
  mapSortForTab,
  mergeRefreshedSavedMap,
} from "@/lib/jobFilters";
import {
  CANDIDATE_LEVELS,
  CITIES,
  DEPARTMENTS,
  JOB_TYPES,
  PLATFORMS,
  SAMPLE_CATEGORIES,
  SAMPLE_FILTERS,
  SAMPLE_HEALTH,
  SAMPLE_JOBS,
  SORT_LABELS,
  WORK_MODELS,
} from "@/lib/sampleData";
import {
  ApplicationStatus,
  CategoriesResponse,
  FilterOptionsResponse,
  HealthResponse,
  JobDetail,
  JobSummary,
  SavedJobEntry,
} from "@/types/job";

type ViewTab = "active" | "expired" | "saved" | "applied";

interface JobExplorerProps {
  initialTab?: ViewTab;
}

const SAVED_STORAGE_KEY = "staj-radar-saved-jobs";
const APPLIED_STORAGE_KEY = "staj-radar-applied-jobs";
const FILTERS_STORAGE_KEY = "staj-radar-web-filters";
const NOTES_STORAGE_KEY = "staj-radar-web-notes";
const HIDDEN_STORAGE_KEY = "staj-radar-web-hidden";

interface PersistedWebFilters {
  department?: string;
  city?: string;
  includeNationwide?: boolean;
  workModel?: string;
  jobType?: string;
  candidateLevel?: string;
  platform?: string;
  sort?: string;
}

function toStringKeyedMap<T>(map: Record<number, T>): Record<string, T> {
  const out: Record<string, T> = {};
  for (const [key, value] of Object.entries(map)) {
    const id = Number(key);
    if (Number.isInteger(id) && id > 0) {
      out[String(id)] = value;
    }
  }
  return out;
}

function fromStringKeyedSaved(
  map: Record<string, SavedJobEntry> | undefined | null
): Record<number, SavedJobEntry> {
  const out: Record<number, SavedJobEntry> = {};
  if (!map || typeof map !== "object") return out;
  for (const [key, value] of Object.entries(map)) {
    const id = Number(key);
    if (Number.isInteger(id) && id > 0 && value && typeof value === "object" && value.job) {
      out[id] = value;
    }
  }
  return out;
}

function fromStringKeyedNotes(
  map: Record<string, string> | undefined | null
): Record<number, string> {
  const out: Record<number, string> = {};
  if (!map || typeof map !== "object") return out;
  for (const [key, value] of Object.entries(map)) {
    const id = Number(key);
    if (Number.isInteger(id) && id > 0 && typeof value === "string" && value.trim() !== "") {
      out[id] = value;
    }
  }
  return out;
}

function fromStringKeyedHidden(
  map: Record<string, true> | undefined | null
): Record<number, true> {
  const out: Record<number, true> = {};
  if (!map || typeof map !== "object") return out;
  for (const [key, value] of Object.entries(map)) {
    const id = Number(key);
    if (Number.isInteger(id) && id > 0 && value) {
      out[id] = true;
    }
  }
  return out;
}

function buildUserSyncPayload(
  saved: Record<number, SavedJobEntry>,
  applied: Record<number, SavedJobEntry>,
  notes: Record<number, string>,
  hidden: Record<number, true>,
  filters: PersistedWebFilters
): UserSyncPayload {
  return {
    saved: toStringKeyedMap(saved),
    applied: toStringKeyedMap(applied),
    notes: toStringKeyedMap(notes),
    hidden: toStringKeyedMap(hidden),
    filters: {
      department: filters.department ?? "",
      city: filters.city ?? "",
      includeNationwide: filters.includeNationwide ?? true,
      workModel: filters.workModel ?? "",
      jobType: filters.jobType ?? "",
      candidateLevel: filters.candidateLevel ?? "",
      platform: filters.platform ?? "",
      sort: filters.sort ?? "newest",
    },
  };
}

function getAccountLabel(user: AuthUser | null): string {
  if (!user) return "Giriş Yap";
  const displayName = user.display_name?.trim();
  if (displayName) {
    return displayName.split(/\s+/)[0];
  }
  const emailPrefix = user.email.split("@")[0]?.trim();
  return emailPrefix || "Hesabım";
}

export function JobExplorer({ initialTab = "active" }: JobExplorerProps) {
  const searchParams = useSearchParams();
  const initialDept = searchParams.get("department") || "";
  const queryTab = searchParams.get("tab");
  const resolvedInitialTab: ViewTab =
    queryTab === "active" ||
    queryTab === "expired" ||
    queryTab === "saved" ||
    queryTab === "applied"
      ? queryTab
      : initialTab;

  const [tab, setTab] = useState<ViewTab>(resolvedInitialTab);
  const [department, setDepartment] = useState<string>(initialDept);
  const [city, setCity] = useState<string>("");
  const [includeNationwide, setIncludeNationwide] = useState<boolean>(true);
  const [workModel, setWorkModel] = useState<string>("");
  const [jobType, setJobType] = useState<string>("");
  const [candidateLevel, setCandidateLevel] = useState<string>("");
  const [platform, setPlatform] = useState<string>("");
  const [sort, setSort] = useState<string>("newest");
  const [days, setDays] = useState<number>(30);
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [page, setPage] = useState<number>(1);
  const limit = 18;

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [categories, setCategories] = useState<CategoriesResponse | null>(null);
  const [filterOptions, setFilterOptions] = useState<FilterOptionsResponse | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [totalPages, setTotalPages] = useState<number>(0);
  const [hasNext, setHasNext] = useState<boolean>(false);

  const [loading, setLoading] = useState<boolean>(true);
  const [savedRefreshing, setSavedRefreshing] = useState<boolean>(false);
  const [appliedRefreshing, setAppliedRefreshing] = useState<boolean>(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [previewMode, setPreviewMode] = useState<boolean>(false);

  const [savedMap, setSavedMap] = useState<Record<number, SavedJobEntry>>({});
  const savedMapRef = useRef<Record<number, SavedJobEntry>>({});
  const [appliedMap, setAppliedMap] = useState<Record<number, SavedJobEntry>>({});
  const appliedMapRef = useRef<Record<number, SavedJobEntry>>({});
  const [notesMap, setNotesMap] = useState<Record<number, string>>({});
  const notesMapRef = useRef<Record<number, string>>({});
  const [hiddenMap, setHiddenMap] = useState<Record<number, true>>({});
  const hiddenMapRef = useRef<Record<number, true>>({});
  const [filtersHydrated, setFiltersHydrated] = useState<boolean>(false);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState<boolean>(false);

  // Account & Cross-Device Sync
  const [authModalOpen, setAuthModalOpen] = useState<boolean>(false);
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [syncStatus, setSyncStatus] = useState<SyncStatus>("idle");
  const [syncError, setSyncError] = useState<string | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);
  const authTokenRef = useRef<string | null>(null);
  const currentFiltersRef = useRef<PersistedWebFilters>({});
  const tabRef = useRef<ViewTab>(resolvedInitialTab);
  const skipNextSyncPushRef = useRef<boolean>(false);
  const lastPushedJsonRef = useRef<string>("");
  const syncTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // API Server URL Modal
  const [apiModalOpen, setApiModalOpen] = useState<boolean>(false);
  const [apiUrlInput, setApiUrlInput] = useState<string>("");
  const [apiUrlStatus, setApiUrlStatus] = useState<string | null>(null);

  // Detail Drawer
  const [selectedJob, setSelectedJob] = useState<JobSummary | null>(null);
  const [jobDetail, setJobDetail] = useState<JobDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const lastHandledIlanRef = useRef<string | null>(null);
  const activeDetailIdRef = useRef<number | null>(null);

  // Load saved + applied + notes + hidden + persisted filters + api url on mount
  useEffect(() => {
    setApiUrlInput(getApiBaseUrl());
    let loadedSaved: Record<number, SavedJobEntry> = {};
    try {
      const raw = localStorage.getItem(SAVED_STORAGE_KEY);
      if (raw) {
        loadedSaved = JSON.parse(raw) as Record<number, SavedJobEntry>;
        setSavedMap(loadedSaved);
      }
    } catch {
      // Ignore storage errors
    }

    try {
      const rawApplied = localStorage.getItem(APPLIED_STORAGE_KEY);
      if (rawApplied) {
        setAppliedMap(JSON.parse(rawApplied) as Record<number, SavedJobEntry>);
      } else {
        const seeded: Record<number, SavedJobEntry> = {};
        for (const [key, entry] of Object.entries(loadedSaved)) {
          if (entry.status === "applied" || entry.status === "interview") {
            seeded[Number(key)] = entry;
          }
        }
        if (Object.keys(seeded).length > 0) {
          setAppliedMap(seeded);
          localStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(seeded));
        }
      }
    } catch {
      // Ignore storage errors
    }

    try {
      const rawNotes = localStorage.getItem(NOTES_STORAGE_KEY);
      if (rawNotes) {
        setNotesMap(JSON.parse(rawNotes) as Record<number, string>);
      }
    } catch {
      // Ignore storage errors
    }

    try {
      const rawHidden = localStorage.getItem(HIDDEN_STORAGE_KEY);
      if (rawHidden) {
        setHiddenMap(JSON.parse(rawHidden) as Record<number, true>);
      }
    } catch {
      // Ignore storage errors
    }

    try {
      const rawFilters = localStorage.getItem(FILTERS_STORAGE_KEY);
      const parsed = rawFilters ? (JSON.parse(rawFilters) as PersistedWebFilters) : {};
      const urlDept = searchParams.get("department");
      const urlCity = searchParams.get("city");
      const urlNationwide = searchParams.get("include_nationwide");
      const urlWorkModel = searchParams.get("work_model");
      const urlJobType = searchParams.get("job_type");
      const urlCandidateLevel = searchParams.get("candidate_level");
      const urlPlatform = searchParams.get("platform");
      const urlSort = searchParams.get("sort");

      if (urlDept === null && typeof parsed?.department === "string") {
        setDepartment(parsed.department);
      }
      if (urlCity !== null) {
        setCity(urlCity);
      } else if (typeof parsed?.city === "string") {
        setCity(parsed.city);
      }
      if (urlNationwide !== null) {
        setIncludeNationwide(urlNationwide !== "false");
      } else if (typeof parsed?.includeNationwide === "boolean") {
        setIncludeNationwide(parsed.includeNationwide);
      }
      if (urlWorkModel !== null) {
        setWorkModel(urlWorkModel);
      } else if (typeof parsed?.workModel === "string") {
        setWorkModel(parsed.workModel);
      }
      if (urlJobType !== null) {
        setJobType(urlJobType);
      } else if (typeof parsed?.jobType === "string") {
        setJobType(parsed.jobType);
      }
      if (urlCandidateLevel !== null) {
        setCandidateLevel(urlCandidateLevel);
      } else if (typeof parsed?.candidateLevel === "string") {
        setCandidateLevel(parsed.candidateLevel);
      }
      if (urlPlatform !== null) {
        setPlatform(urlPlatform);
      } else if (typeof parsed?.platform === "string") {
        setPlatform(parsed.platform);
      }
      if (urlSort !== null) {
        setSort(mapSortForTab(urlSort, resolvedInitialTab));
      } else if (typeof parsed?.sort === "string") {
        setSort(mapSortForTab(parsed.sort, resolvedInitialTab));
      }
    } catch {
      // Ignore storage errors
    } finally {
      setFiltersHydrated(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const persistedFilters = useMemo<PersistedWebFilters>(
    () => ({
      department,
      city,
      includeNationwide,
      workModel,
      jobType,
      candidateLevel,
      platform,
      sort,
    }),
    [
      department,
      city,
      includeNationwide,
      workModel,
      jobType,
      candidateLevel,
      platform,
      sort,
    ]
  );

  // Persist active filter preferences after initial hydration
  useEffect(() => {
    currentFiltersRef.current = persistedFilters;
    if (!filtersHydrated) return;
    try {
      localStorage.setItem(FILTERS_STORAGE_KEY, JSON.stringify(persistedFilters));
    } catch {
      // Ignore storage errors
    }
  }, [filtersHydrated, persistedFilters]);

  // Keep refs in sync for tab refresh and cloud sync
  useEffect(() => {
    savedMapRef.current = savedMap;
  }, [savedMap]);

  useEffect(() => {
    appliedMapRef.current = appliedMap;
  }, [appliedMap]);

  useEffect(() => {
    notesMapRef.current = notesMap;
  }, [notesMap]);

  useEffect(() => {
    hiddenMapRef.current = hiddenMap;
  }, [hiddenMap]);

  useEffect(() => {
    tabRef.current = tab;
  }, [tab]);

  const applySyncedResponse = useCallback(
    (resp: UserSyncResponse, respectUrlOverrides = false) => {
      const nextSaved = fromStringKeyedSaved(resp.saved);
      const nextApplied = fromStringKeyedSaved(resp.applied);
      const nextNotes = fromStringKeyedNotes(resp.notes);
      const nextHidden = fromStringKeyedHidden(resp.hidden);

      const serverFilters =
        resp.filters && typeof resp.filters === "object" ? resp.filters : {};
      const hasServerFilters = Object.keys(serverFilters).length > 0;

      const effectiveFilters: PersistedWebFilters = {
        ...currentFiltersRef.current,
      };
      if (hasServerFilters) {
        if (
          typeof serverFilters.department === "string" &&
          (!respectUrlOverrides || searchParams.get("department") === null)
        ) {
          effectiveFilters.department = serverFilters.department;
        }
        if (
          typeof serverFilters.city === "string" &&
          (!respectUrlOverrides || searchParams.get("city") === null)
        ) {
          effectiveFilters.city = serverFilters.city;
        }
        if (
          typeof serverFilters.includeNationwide === "boolean" &&
          (!respectUrlOverrides || searchParams.get("include_nationwide") === null)
        ) {
          effectiveFilters.includeNationwide = serverFilters.includeNationwide;
        }
        if (
          typeof serverFilters.workModel === "string" &&
          (!respectUrlOverrides || searchParams.get("work_model") === null)
        ) {
          effectiveFilters.workModel = serverFilters.workModel;
        }
        if (
          typeof serverFilters.jobType === "string" &&
          (!respectUrlOverrides || searchParams.get("job_type") === null)
        ) {
          effectiveFilters.jobType = serverFilters.jobType;
        }
        if (
          typeof serverFilters.candidateLevel === "string" &&
          (!respectUrlOverrides || searchParams.get("candidate_level") === null)
        ) {
          effectiveFilters.candidateLevel = serverFilters.candidateLevel;
        }
        if (
          typeof serverFilters.platform === "string" &&
          (!respectUrlOverrides || searchParams.get("platform") === null)
        ) {
          effectiveFilters.platform = serverFilters.platform;
        }
        if (
          typeof serverFilters.sort === "string" &&
          (!respectUrlOverrides || searchParams.get("sort") === null)
        ) {
          effectiveFilters.sort = mapSortForTab(serverFilters.sort, tabRef.current);
        }
      }

      const normalizedPayload = buildUserSyncPayload(
        nextSaved,
        nextApplied,
        nextNotes,
        nextHidden,
        effectiveFilters
      );

      skipNextSyncPushRef.current = true;
      lastPushedJsonRef.current = JSON.stringify(normalizedPayload);

      savedMapRef.current = nextSaved;
      appliedMapRef.current = nextApplied;
      notesMapRef.current = nextNotes;
      hiddenMapRef.current = nextHidden;
      currentFiltersRef.current = normalizedPayload.filters;

      try {
        localStorage.setItem(SAVED_STORAGE_KEY, JSON.stringify(nextSaved));
        localStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(nextApplied));
        localStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(nextNotes));
        localStorage.setItem(HIDDEN_STORAGE_KEY, JSON.stringify(nextHidden));
        if (hasServerFilters) {
          localStorage.setItem(
            FILTERS_STORAGE_KEY,
            JSON.stringify(normalizedPayload.filters)
          );
        }
      } catch {
        // Ignore storage errors
      }

      setSavedMap(nextSaved);
      setAppliedMap(nextApplied);
      setNotesMap(nextNotes);
      setHiddenMap(nextHidden);

      if (hasServerFilters) {
        setDepartment(normalizedPayload.filters.department ?? "");
        setCity(normalizedPayload.filters.city ?? "");
        setIncludeNationwide(normalizedPayload.filters.includeNationwide ?? true);
        setWorkModel(normalizedPayload.filters.workModel ?? "");
        setJobType(normalizedPayload.filters.jobType ?? "");
        setCandidateLevel(normalizedPayload.filters.candidateLevel ?? "");
        setPlatform(normalizedPayload.filters.platform ?? "");
        setSort(normalizedPayload.filters.sort ?? "newest");
      }

      setLastSyncedAt(resp.updated_at || new Date().toISOString());
      setSyncStatus("synced");
      setSyncError(null);
    },
    [searchParams]
  );

  // Hydrate authenticated user & synced state on mount when token exists
  useEffect(() => {
    if (previewMode || !filtersHydrated) return;
    const token = getStoredAuthToken();
    if (!token) return;

    let cancelled = false;
    authTokenRef.current = token;
    Promise.all([fetchCurrentUser(token), fetchSyncedState(token)])
      .then(([user, synced]) => {
        if (cancelled) return;
        applySyncedResponse(synced, true);
        setAuthUser(user);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof AuthApiError && (err.status === 401 || err.status === 403)) {
          clearStoredAuthToken();
          authTokenRef.current = null;
          setAuthUser(null);
          setSyncStatus("idle");
          setSyncError(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [previewMode, filtersHydrated, applySyncedResponse]);

  // Debounced cloud sync push whenever local user data or filters change
  useEffect(() => {
    if (!authUser || !filtersHydrated || previewMode) return;
    const token = authTokenRef.current;
    if (!token) return;

    if (skipNextSyncPushRef.current) {
      skipNextSyncPushRef.current = false;
      return;
    }

    const payload = buildUserSyncPayload(
      savedMap,
      appliedMap,
      notesMap,
      hiddenMap,
      persistedFilters
    );
    const serialized = JSON.stringify(payload);
    if (serialized === lastPushedJsonRef.current) {
      return;
    }

    if (syncTimerRef.current) {
      clearTimeout(syncTimerRef.current);
    }
    syncTimerRef.current = setTimeout(() => {
      syncTimerRef.current = null;
      const activeToken = authTokenRef.current;
      if (!activeToken) return;
      setSyncStatus("syncing");
      setSyncError(null);
      pushSyncedState(activeToken, payload)
        .then((resp) => {
          if (authTokenRef.current !== activeToken) return;
          lastPushedJsonRef.current = serialized;
          setLastSyncedAt(resp.updated_at || new Date().toISOString());
          setSyncStatus("synced");
          setSyncError(null);
        })
        .catch((err) => {
          if (authTokenRef.current !== activeToken) return;
          if (err instanceof AuthApiError && (err.status === 401 || err.status === 403)) {
            clearStoredAuthToken();
            authTokenRef.current = null;
            setAuthUser(null);
            setSyncStatus("idle");
            setSyncError(null);
            return;
          }
          setSyncStatus("error");
          setSyncError(
            err instanceof Error ? err.message : "Eşitleme sırasında bir hata oluştu."
          );
        });
    }, 600);

    return () => {
      if (syncTimerRef.current) {
        clearTimeout(syncTimerRef.current);
        syncTimerRef.current = null;
      }
    };
  }, [
    authUser,
    filtersHydrated,
    previewMode,
    savedMap,
    appliedMap,
    notesMap,
    hiddenMap,
    persistedFilters,
  ]);

  const handleAuthSuccess = useCallback(
    async (auth: AuthResponse) => {
      setStoredAuthToken(auth.token);
      authTokenRef.current = auth.token;
      setSyncStatus("syncing");
      setSyncError(null);

      const localPayload = buildUserSyncPayload(
        savedMapRef.current,
        appliedMapRef.current,
        notesMapRef.current,
        hiddenMapRef.current,
        currentFiltersRef.current
      );

      try {
        const merged = await mergeSyncedState(auth.token, localPayload);
        applySyncedResponse(merged, false);
        setAuthUser(auth.user);
      } catch (err) {
        skipNextSyncPushRef.current = true;
        setAuthUser(auth.user);
        setSyncStatus("error");
        setSyncError(
          err instanceof Error
            ? err.message
            : "Veriler eşitlenirken bir hata oluştu. Tekrar deneyebilirsiniz."
        );
      }
    },
    [applySyncedResponse]
  );

  const handleSyncNow = useCallback(async () => {
    const token = authTokenRef.current;
    if (!token) return;
    setSyncStatus("syncing");
    setSyncError(null);
    const localPayload = buildUserSyncPayload(
      savedMapRef.current,
      appliedMapRef.current,
      notesMapRef.current,
      hiddenMapRef.current,
      currentFiltersRef.current
    );
    try {
      const merged = await mergeSyncedState(token, localPayload);
      applySyncedResponse(merged, false);
    } catch (err) {
      if (err instanceof AuthApiError && (err.status === 401 || err.status === 403)) {
        clearStoredAuthToken();
        authTokenRef.current = null;
        setAuthUser(null);
        setSyncStatus("idle");
        setSyncError(null);
        return;
      }
      setSyncStatus("error");
      setSyncError(
        err instanceof Error ? err.message : "Eşitleme sırasında bir hata oluştu."
      );
    }
  }, [applySyncedResponse]);

  const handleLogout = useCallback(async () => {
    if (syncTimerRef.current) {
      clearTimeout(syncTimerRef.current);
      syncTimerRef.current = null;
    }
    const token = authTokenRef.current;
    if (token) {
      await logoutAccount(token).catch(() => undefined);
    }
    clearStoredAuthToken();
    authTokenRef.current = null;
    lastPushedJsonRef.current = "";
    skipNextSyncPushRef.current = false;
    setAuthUser(null);
    setSyncStatus("idle");
    setSyncError(null);
    setLastSyncedAt(null);
  }, []);

  // Refresh saved or applied jobs from API when entering tab
  useEffect(() => {
    if ((tab !== "saved" && tab !== "applied") || previewMode) return;
    const targetRef = tab === "applied" ? appliedMapRef.current : savedMapRef.current;
    const ids = Object.keys(targetRef)
      .map((id) => Number(id))
      .filter((id) => Number.isFinite(id) && id > 0);
    if (ids.length === 0) return;

    let cancelled = false;
    if (tab === "applied") {
      setAppliedRefreshing(true);
    } else {
      setSavedRefreshing(true);
    }
    Promise.allSettled(ids.map((id) => fetchJobDetail(id)))
      .then((results) => {
        if (cancelled) return;
        const setter = tab === "applied" ? setAppliedMap : setSavedMap;
        const storageKey = tab === "applied" ? APPLIED_STORAGE_KEY : SAVED_STORAGE_KEY;
        setter((prev) => {
          const merged = mergeRefreshedSavedMap(prev, results);
          if (merged !== prev) {
            try {
              localStorage.setItem(storageKey, JSON.stringify(merged));
            } catch {
              // Ignore storage errors
            }
          }
          return merged;
        });
      })
      .finally(() => {
        if (!cancelled) {
          if (tab === "applied") {
            setAppliedRefreshing(false);
          } else {
            setSavedRefreshing(false);
          }
        }
      });

    return () => {
      cancelled = true;
    };
  }, [tab, previewMode]);

  // Debounce search query
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const persistSavedMap = (next: Record<number, SavedJobEntry>) => {
    setSavedMap(next);
    try {
      localStorage.setItem(SAVED_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage errors
    }
  };

  const persistAppliedMap = (next: Record<number, SavedJobEntry>) => {
    setAppliedMap(next);
    try {
      localStorage.setItem(APPLIED_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage errors
    }
  };

  const handleChangeNote = useCallback((jobId: number, note: string) => {
    setNotesMap((prev) => {
      const next = { ...prev };
      if (note.trim() === "") {
        delete next[jobId];
      } else {
        next[jobId] = note;
      }
      try {
        localStorage.setItem(NOTES_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  const persistHiddenMap = useCallback((next: Record<number, true>) => {
    setHiddenMap(next);
    try {
      localStorage.setItem(HIDDEN_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage errors
    }
  }, []);

  const handleClearHiddenJobs = useCallback(() => {
    persistHiddenMap({});
  }, [persistHiddenMap]);

  const handleToggleSave = (job: JobSummary) => {
    const next = { ...savedMap };
    if (next[job.id]) {
      delete next[job.id];
    } else {
      next[job.id] = {
        job,
        status: appliedMap[job.id]?.status === "interview" ? "interview" : "saved",
        savedAt: new Date().toISOString(),
      };
    }
    persistSavedMap(next);
  };

  const handleToggleApplied = (job: JobSummary) => {
    const nextApplied = { ...appliedMap };
    if (nextApplied[job.id]) {
      delete nextApplied[job.id];
      persistAppliedMap(nextApplied);
      if (savedMap[job.id] && savedMap[job.id].status !== "saved") {
        persistSavedMap({
          ...savedMap,
          [job.id]: { ...savedMap[job.id], status: "saved" },
        });
      }
    } else {
      const entry: SavedJobEntry = {
        job,
        status: "applied",
        savedAt: new Date().toISOString(),
      };
      nextApplied[job.id] = entry;
      persistAppliedMap(nextApplied);
      if (savedMap[job.id]) {
        persistSavedMap({
          ...savedMap,
          [job.id]: { ...savedMap[job.id], job, status: "applied" },
        });
      }
    }
  };

  const handleChangeStatus = (job: JobSummary, status: ApplicationStatus) => {
    const entry: SavedJobEntry = {
      job,
      status,
      savedAt: savedMap[job.id]?.savedAt || new Date().toISOString(),
    };
    persistSavedMap({
      ...savedMap,
      [job.id]: entry,
    });
    if (status === "applied" || status === "interview") {
      persistAppliedMap({
        ...appliedMap,
        [job.id]: {
          job,
          status,
          savedAt: appliedMap[job.id]?.savedAt || new Date().toISOString(),
        },
      });
    } else if (appliedMap[job.id]) {
      const nextApplied = { ...appliedMap };
      delete nextApplied[job.id];
      persistAppliedMap(nextApplied);
    }
  };

  const loadMeta = useCallback(async () => {
    if (previewMode) {
      setHealth(SAMPLE_HEALTH);
      setCategories(SAMPLE_CATEGORIES);
      setFilterOptions(SAMPLE_FILTERS);
      return;
    }
    try {
      const [h, c, f] = await Promise.all([
        fetchHealth(),
        fetchCategories(),
        fetchFilters().catch(() => null),
      ]);
      setHealth(h);
      setCategories(c);
      setFilterOptions(f);
    } catch {
      // Handled by main fetch
    }
  }, [previewMode]);

  const loadJobs = useCallback(async () => {
    if (tab === "saved" || tab === "applied") {
      setLoading(false);
      setApiError(null);
      return;
    }

    setLoading(true);
    setApiError(null);

    if (previewMode) {
      const isExpired = tab === "expired";
      const baseList = SAMPLE_JOBS.filter((j) => (isExpired ? !j.is_active : j.is_active));
      const filtered = filterAndSortJobs(baseList, {
        department,
        city,
        includeNationwide,
        workModel,
        jobType,
        candidateLevel,
        platform,
        search: debouncedSearch,
        sort,
        days: isExpired ? days : undefined,
      });
      setJobs(filtered);
      setTotal(filtered.length);
      setTotalPages(filtered.length > 0 ? 1 : 0);
      setHasNext(false);
      setLoading(false);
      return;
    }

    try {
      const data = await fetchJobs({
        tab: tab === "expired" ? "expired" : "active",
        department: department || undefined,
        city: city || undefined,
        include_nationwide: includeNationwide,
        work_model: workModel || undefined,
        job_type: jobType || undefined,
        candidate_level: candidateLevel || undefined,
        platform: platform || undefined,
        sort,
        days: tab === "expired" ? days : undefined,
        q: debouncedSearch || undefined,
        page,
        limit,
      });
      setJobs(data.items);
      setTotal(data.total);
      setTotalPages(data.total_pages);
      setHasNext(data.has_next);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Backend API sunucusuna ulaşılamadı.";
      setApiError(
        `Backend API bağlantısı kurulamadı (${getApiBaseUrl()}). ${message}`
      );
      setJobs([]);
      setTotal(0);
      setTotalPages(0);
      setHasNext(false);
    } finally {
      setLoading(false);
    }
  }, [
    tab,
    previewMode,
    department,
    city,
    includeNationwide,
    workModel,
    jobType,
    candidateLevel,
    platform,
    sort,
    days,
    debouncedSearch,
    page,
  ]);

  useEffect(() => {
    loadMeta();
  }, [loadMeta]);

  useEffect(() => {
    if (!filtersHydrated) return;
    loadJobs();
  }, [filtersHydrated, loadJobs]);

  const syncIlanQueryParam = useCallback((jobId: number | null) => {
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    if (jobId && Number.isFinite(jobId) && jobId > 0) {
      url.searchParams.set("ilan", String(jobId));
    } else {
      url.searchParams.delete("ilan");
    }
    const nextUrl = `${url.pathname}${url.search}${url.hash}`;
    window.history.replaceState(null, "", nextUrl);
  }, []);

  const openDetail = useCallback(
    async (job: JobSummary, syncUrl = true) => {
      activeDetailIdRef.current = job.id;
      setSelectedJob(job);
      setJobDetail(null);
      setDetailError(null);
      if (syncUrl) {
        lastHandledIlanRef.current = String(job.id);
        syncIlanQueryParam(job.id);
      }

      if (previewMode) {
        const found = SAMPLE_JOBS.find((s) => s.id === job.id) || null;
        if (found) {
          setSelectedJob(found);
          setJobDetail(found);
        } else {
          setDetailError("İlan önizleme verisinde bulunamadı.");
        }
        return;
      }

      setDetailLoading(true);
      try {
        const detail = await fetchJobDetail(job.id);
        if (activeDetailIdRef.current === job.id) {
          setJobDetail(detail);
          setSelectedJob(detail);
        }
      } catch (err) {
        if (activeDetailIdRef.current === job.id) {
          setDetailError(
            err instanceof Error ? err.message : "İlan detayı yüklenemedi."
          );
        }
      } finally {
        if (activeDetailIdRef.current === job.id) {
          setDetailLoading(false);
        }
      }
    },
    [previewMode, syncIlanQueryParam]
  );

  const closeDetail = useCallback(() => {
    activeDetailIdRef.current = null;
    lastHandledIlanRef.current = null;
    setSelectedJob(null);
    setJobDetail(null);
    setDetailError(null);
    syncIlanQueryParam(null);
  }, [syncIlanQueryParam]);

  const handleHideJob = useCallback(
    (job: JobSummary) => {
      const next: Record<number, true> = { ...hiddenMap, [job.id]: true };
      persistHiddenMap(next);
      if (activeDetailIdRef.current === job.id) {
        closeDetail();
      }
    },
    [hiddenMap, persistHiddenMap, closeDetail]
  );

  const handleToggleHideFromDrawer = useCallback(
    (job: JobSummary) => {
      if (hiddenMap[job.id]) {
        const next = { ...hiddenMap };
        delete next[job.id];
        persistHiddenMap(next);
      } else {
        handleHideJob(job);
      }
    },
    [hiddenMap, persistHiddenMap, handleHideJob]
  );

  const urlIlan = searchParams.get("ilan");
  useEffect(() => {
    if (!urlIlan) return;
    if (lastHandledIlanRef.current === urlIlan) return;
    const ilanId = Number(urlIlan);
    if (!Number.isInteger(ilanId) || ilanId <= 0) return;

    lastHandledIlanRef.current = urlIlan;
    const existing =
      jobs.find((j) => j.id === ilanId) ||
      savedMapRef.current[ilanId]?.job ||
      appliedMapRef.current[ilanId]?.job ||
      (previewMode ? SAMPLE_JOBS.find((j) => j.id === ilanId) : undefined);

    const targetJob: JobSummary = existing ?? {
      id: ilanId,
      title: "İlan yükleniyor...",
      company_name: "Staj Radar",
      company_logo_url: null,
      job_url: "#",
      location: null,
      work_model: null,
      job_type: null,
      short_summary: null,
      published_at: null,
      application_deadline: null,
      department_category: null,
      source_platform: "",
      alternate_sources: [],
      is_active: true,
      expired_at: null,
      scraped_at: new Date().toISOString(),
    };

    void openDetail(targetJob, false);
  }, [urlIlan, jobs, previewMode, openDetail]);

  const resetFilters = () => {
    setDepartment("");
    setCity("");
    setIncludeNationwide(true);
    setWorkModel("");
    setJobType("");
    setCandidateLevel("");
    setPlatform("");
    setDays(30);
    setSort(mapSortForTab("", tab));
    setSearchInput("");
    setDebouncedSearch("");
    setPage(1);
  };

  const activeChips = useMemo(() => {
    const list: { key: string; label: string; clear: () => void }[] = [];
    if (department) {
      list.push({
        key: "dept",
        label: `Bölüm: ${department}`,
        clear: () => {
          setDepartment("");
          setPage(1);
        },
      });
    }
    if (debouncedSearch.trim()) {
      list.push({
        key: "q",
        label: `Arama: "${debouncedSearch.trim()}"`,
        clear: () => {
          setSearchInput("");
          setDebouncedSearch("");
          setPage(1);
        },
      });
    }
    if (city.trim()) {
      list.push({
        key: "city",
        label: `Şehir: ${city.trim()}`,
        clear: () => {
          setCity("");
          setPage(1);
        },
      });
    }
    if (workModel) {
      list.push({
        key: "wm",
        label: `Çalışma: ${workModel}`,
        clear: () => {
          setWorkModel("");
          setPage(1);
        },
      });
    }
    if (jobType) {
      list.push({
        key: "jt",
        label: `Tür: ${jobType}`,
        clear: () => {
          setJobType("");
          setPage(1);
        },
      });
    }
    if (candidateLevel) {
      list.push({
        key: "cl",
        label: `Aday Seviyesi: ${candidateLevel}`,
        clear: () => {
          setCandidateLevel("");
          setPage(1);
        },
      });
    }
    if (platform) {
      list.push({
        key: "platform",
        label: `Platform: ${platform}`,
        clear: () => {
          setPlatform("");
          setPage(1);
        },
      });
    }
    if (tab === "expired" && days !== 30) {
      list.push({
        key: "days",
        label: `Son ${days} gün`,
        clear: () => {
          setDays(30);
          setPage(1);
        },
      });
    }
    return list;
  }, [department, debouncedSearch, city, workModel, jobType, candidateLevel, platform, tab, days]);

  const savedEntries = useMemo(() => Object.values(savedMap), [savedMap]);
  const appliedEntries = useMemo(() => Object.values(appliedMap), [appliedMap]);
  const savedAtById = useMemo(() => {
    const out: Record<number, string> = {};
    for (const entry of savedEntries) {
      out[entry.job.id] = entry.savedAt;
    }
    return out;
  }, [savedEntries]);
  const appliedAtById = useMemo(() => {
    const out: Record<number, string> = {};
    for (const entry of appliedEntries) {
      out[entry.job.id] = entry.savedAt;
    }
    return out;
  }, [appliedEntries]);
  const filteredSavedJobs = useMemo(
    () =>
      filterAndSortJobs(
        savedEntries.map((e) => e.job),
        {
          department,
          city,
          includeNationwide,
          workModel,
          jobType,
          candidateLevel,
          platform,
          search: debouncedSearch,
          sort,
          savedAtById,
        }
      ),
    [
      savedEntries,
      savedAtById,
      department,
      city,
      includeNationwide,
      workModel,
      jobType,
      candidateLevel,
      platform,
      debouncedSearch,
      sort,
    ]
  );
  const filteredAppliedJobs = useMemo(
    () =>
      filterAndSortJobs(
        appliedEntries.map((e) => e.job),
        {
          department,
          city,
          includeNationwide,
          workModel,
          jobType,
          candidateLevel,
          platform,
          search: debouncedSearch,
          sort,
          savedAtById: appliedAtById,
        }
      ),
    [
      appliedEntries,
      appliedAtById,
      department,
      city,
      includeNationwide,
      workModel,
      jobType,
      candidateLevel,
      platform,
      debouncedSearch,
      sort,
    ]
  );
  const rawDisplayedJobs =
    tab === "saved"
      ? filteredSavedJobs
      : tab === "applied"
      ? filteredAppliedJobs
      : jobs;
  const hiddenCount = useMemo(() => Object.keys(hiddenMap).length, [hiddenMap]);
  const displayedJobs = useMemo(
    () => rawDisplayedJobs.filter((j) => !hiddenMap[j.id]),
    [rawDisplayedJobs, hiddenMap]
  );

  const platformOptions = useMemo(() => {
    const apiPlatforms = filterOptions?.platforms?.map((p) => p.name).filter(Boolean) ?? [];
    return apiPlatforms.length > 0 ? apiPlatforms : PLATFORMS;
  }, [filterOptions]);

  const cityOptions = useMemo(() => {
    const apiCities = filterOptions?.cities?.filter(Boolean) ?? [];
    return apiCities.length > 0 ? apiCities : CITIES;
  }, [filterOptions]);

  const workModelOptions = useMemo(() => {
    const apiWorkModels = filterOptions?.work_models?.filter(Boolean) ?? [];
    return apiWorkModels.length > 0 ? apiWorkModels : WORK_MODELS;
  }, [filterOptions]);

  const jobTypeOptions = useMemo(() => {
    const apiJobTypes = filterOptions?.job_types?.filter(Boolean) ?? [];
    return apiJobTypes.length > 0 ? apiJobTypes : JOB_TYPES;
  }, [filterOptions]);

  const candidateLevelOptions = useMemo(() => {
    const apiCandidateLevels = filterOptions?.candidate_levels?.filter(Boolean) ?? [];
    return apiCandidateLevels.length > 0 ? apiCandidateLevels : CANDIDATE_LEVELS;
  }, [filterOptions]);

  const sortOptions = useMemo(
    () => getSortOptionsForTab(tab, filterOptions?.sort_options),
    [tab, filterOptions]
  );

  const departmentPills = useMemo(() => {
    if (tab === "active") {
      return categories?.categories || [];
    }
    return DEPARTMENTS.map((name) => ({ name, count: 0 }));
  }, [tab, categories]);

  const handleSaveApiConfig = async () => {
    setApiUrlStatus("Test ediliyor...");
    const target = apiUrlInput.trim().replace(/\/+$/, "") || getDefaultApiUrl();
    try {
      const h = await fetchHealth(target);
      setApiBaseUrl(target);
      setPreviewMode(false);
      setHealth(h);
      const [cats, filters] = await Promise.all([
        fetchCategories(target),
        fetchFilters(target).catch(() => null),
      ]);
      setCategories(cats);
      setFilterOptions(filters);
      setApiUrlStatus(`Bağlandı: ${h.active_jobs} aktif ilan`);
      setTimeout(() => {
        setApiModalOpen(false);
        setApiUrlStatus(null);
      }, 700);
    } catch {
      setApiUrlStatus("Bu adresten yanıt alınamadı. URL'yi veya sunucuyu kontrol edin.");
    }
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="wrap app-header__inner">
          <div className="app-header__left">
            <Link href="/" className="brand-link">
              <BrandMark size={26} />
              <span>Staj Radar</span>
            </Link>
          </div>

          <div className="app-header__right">
            {health && (
              <div className="health-chip" aria-live="polite">
                <span className="health-dot" aria-hidden="true" />
                <span>
                  {previewMode ? "Önizleme" : "Canlı"} · <strong className="mono">{health.active_jobs}</strong> aktif
                </span>
              </div>
            )}

            <button
              id="header-auth-btn"
              type="button"
              className={`account-btn ${authUser ? "account-btn--signed-in" : ""}`}
              onClick={() => setAuthModalOpen(true)}
              aria-label={authUser ? `Hesabım: ${authUser.email}` : "Giriş Yap"}
              title={authUser ? authUser.email : "Giriş Yap / Kayıt Ol"}
            >
              <User size={16} aria-hidden="true" />
              <span className="account-btn__label">{getAccountLabel(authUser)}</span>
              {authUser && (
                <span
                  className={`account-btn__dot account-btn__dot--${syncStatus}`}
                  aria-hidden="true"
                />
              )}
            </button>

            <button
              type="button"
              className="icon-btn"
              onClick={() => {
                setApiUrlInput(getApiBaseUrl());
                setApiUrlStatus(null);
                setApiModalOpen(true);
              }}
              aria-label="API sunucu ayarları"
              title="API sunucu ayarları"
            >
              <Server size={18} />
            </button>

            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="wrap app-main">
        {/* Offline / Preview Banner */}
        {(apiError || previewMode) && (
          <div className="banner-notice" role="status">
            <span>
              {previewMode
                ? "Şu anda örnek önizleme verisi görüntüleniyor. Canlı veritabanı için FastAPI sunucusunu başlatabilirsiniz."
                : `${apiError} Backend'i başlatmak için: python3 main.py --api`}
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              {previewMode ? (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ minHeight: 34, padding: "0 12px", fontSize: 13 }}
                  onClick={() => setPreviewMode(false)}
                >
                  <RefreshCw size={14} /> Canlı API&apos;ye bağlan
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ minHeight: 34, padding: "0 12px", fontSize: 13 }}
                    onClick={loadJobs}
                  >
                    <RefreshCw size={14} /> Yeniden dene
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ minHeight: 34, padding: "0 12px", fontSize: 13 }}
                    onClick={() => setPreviewMode(true)}
                  >
                    Önizleme verisiyle incele
                  </button>
                </>
              )}
            </div>
          </div>
        )}

        {/* Prominent Top Search Bar */}
        <form
          className="explorer-search-bar"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            setDebouncedSearch(searchInput);
            setPage(1);
          }}
        >
          <div className="explorer-search-bar__input-wrap">
            <Search
              size={16}
              style={{
                position: "absolute",
                left: 4,
                color: "var(--muted)",
                pointerEvents: "none",
              }}
            />
            <input
              type="search"
              className="explorer-search-bar__input"
              aria-label="İlanlarda ara"
              placeholder="Pozisyon, şirket veya beceri ara (ör. Python, Finans, Staj)..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </div>
          {searchInput && (
            <button
              type="button"
              className="icon-btn"
              style={{ width: 34, height: 34 }}
              aria-label="Aramayı temizle"
              onClick={() => {
                setSearchInput("");
                setDebouncedSearch("");
                setPage(1);
              }}
            >
              <X size={15} />
            </button>
          )}
          <button
            type="submit"
            className="btn btn-coral"
            style={{ minHeight: 38, padding: "0 18px", fontSize: 13.5 }}
          >
            Ara
          </button>
        </form>

        {/* Top Toolbar */}
        <div className="explorer-toolbar">
          <div className="segmented-tabs" role="tablist" aria-label="İlan görünümü">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "active"}
              className={`segmented-tab ${tab === "active" ? "segmented-tab--active" : ""}`}
              onClick={() => {
                setTab("active");
                setSort((prev) => mapSortForTab(prev, "active"));
                setPage(1);
              }}
            >
              Aktif İlanlar
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "expired"}
              className={`segmented-tab ${tab === "expired" ? "segmented-tab--active" : ""}`}
              onClick={() => {
                setTab("expired");
                setSort((prev) => mapSortForTab(prev, "expired"));
                setPage(1);
              }}
            >
              Geçmiş
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "saved"}
              className={`segmented-tab ${tab === "saved" ? "segmented-tab--active" : ""}`}
              onClick={() => {
                setTab("saved");
                setSort((prev) => mapSortForTab(prev, "saved"));
                setPage(1);
              }}
            >
              Kaydedilenler ({savedEntries.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "applied"}
              className={`segmented-tab ${tab === "applied" ? "segmented-tab--active" : ""}`}
              onClick={() => {
                setTab("applied");
                setSort((prev) => mapSortForTab(prev, "applied"));
                setPage(1);
              }}
            >
              Başvurulanlar ({appliedEntries.length})
            </button>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span className="muted" style={{ fontSize: 13.5 }}>
              {tab === "saved"
                ? savedRefreshing
                  ? "Kayıtlar güncelleniyor..."
                  : activeChips.length > 0
                  ? `${displayedJobs.length} / ${savedEntries.length} kayıtlı ilan`
                  : `${savedEntries.length} kayıtlı ilan`
                : tab === "applied"
                ? appliedRefreshing
                  ? "Başvurular güncelleniyor..."
                  : activeChips.length > 0
                  ? `${displayedJobs.length} / ${appliedEntries.length} başvurulan ilan`
                  : `${appliedEntries.length} başvurulan ilan`
                : loading
                ? "İlanlar yükleniyor..."
                : `Toplam ${total} ilan`}
            </span>

            <button
              type="button"
              className="btn btn-secondary mobile-filter-toggle"
              aria-expanded={mobileFiltersOpen}
              onClick={() => setMobileFiltersOpen((v) => !v)}
            >
              <SlidersHorizontal size={15} />
              <span>Filtreler</span>
            </button>
          </div>
        </div>

        {/* Department Pills */}
        <div className="dept-scroll" role="group" aria-label="Bölüm filtreleri">
          <button
            type="button"
            onClick={() => {
              setDepartment("");
              setPage(1);
            }}
            className={`dept-pill ${department === "" ? "dept-pill--active" : ""}`}
          >
            <span>Tümü</span>
            {tab === "active" && (
              <span className="dept-pill__count">{categories?.total_active_jobs ?? 0}</span>
            )}
          </button>
          {departmentPills.map((cat) => (
            <button
              key={cat.name}
              type="button"
              onClick={() => {
                setDepartment((prev) => (prev === cat.name ? "" : cat.name));
                setPage(1);
              }}
              className={`dept-pill ${department === cat.name ? "dept-pill--active" : ""}`}
            >
              <span>{cat.name}</span>
              {tab === "active" && <span className="dept-pill__count">{cat.count}</span>}
            </button>
          ))}
        </div>

        <div className="explorer-layout">
          {/* Sidebar Filters */}
          <aside
            className={`filter-sidebar ${mobileFiltersOpen ? "filter-sidebar--open" : ""}`}
            aria-label="Filtre paneli"
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <span style={{ fontFamily: "var(--font-display)", fontSize: 16, fontWeight: 500 }}>
                Filtreler
              </span>
              {activeChips.length > 0 && (
                <button
                  type="button"
                  onClick={resetFilters}
                  style={{
                    border: 0,
                    background: "transparent",
                    color: "var(--accent)",
                    fontSize: 13,
                    fontWeight: 500,
                    cursor: "pointer",
                  }}
                >
                  Temizle
                </button>
              )}
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-search" className="filter-label">
                Anahtar Kelime
              </label>
              <div style={{ position: "relative" }}>
                <input
                  id="explorer-search"
                  type="search"
                  className="input-control"
                  style={{ paddingLeft: 34 }}
                  placeholder="Pozisyon, şirket, Python..."
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                />
                <Search
                  size={15}
                  style={{
                    position: "absolute",
                    left: 11,
                    top: "50%",
                    transform: "translateY(-50%)",
                    color: "var(--muted)",
                    pointerEvents: "none",
                  }}
                />
              </div>
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-city" className="filter-label">
                Şehir
              </label>
              <input
                id="explorer-city"
                type="text"
                list="explorer-city-list"
                className="input-control"
                placeholder="Ör. İstanbul, Ankara"
                value={city}
                onChange={(e) => {
                  setCity(e.target.value);
                  setPage(1);
                }}
              />
              <datalist id="explorer-city-list">
                {cityOptions.map((c) => (
                  <option key={c} value={c} />
                ))}
              </datalist>

              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  fontSize: 13,
                  color: "var(--muted)",
                  marginTop: 4,
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={includeNationwide}
                  onChange={(e) => {
                    setIncludeNationwide(e.target.checked);
                    setPage(1);
                  }}
                />
                <span>Tüm Türkiye ilanları dahil</span>
              </label>
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-candidate-level" className="filter-label">
                Aday Seviyesi
              </label>
              <select
                id="explorer-candidate-level"
                className="input-control"
                value={candidateLevel}
                onChange={(e) => {
                  setCandidateLevel(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Tümü</option>
                {candidateLevelOptions.map((cl) => (
                  <option key={cl} value={cl}>
                    {cl}
                  </option>
                ))}
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-work-model" className="filter-label">
                Çalışma Şekli
              </label>
              <select
                id="explorer-work-model"
                className="input-control"
                value={workModel}
                onChange={(e) => {
                  setWorkModel(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Tümü</option>
                {workModelOptions.map((wm) => (
                  <option key={wm} value={wm}>
                    {wm}
                  </option>
                ))}
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-job-type" className="filter-label">
                İlan Türü
              </label>
              <select
                id="explorer-job-type"
                className="input-control"
                value={jobType}
                onChange={(e) => {
                  setJobType(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Tümü</option>
                {jobTypeOptions.map((jt) => (
                  <option key={jt} value={jt}>
                    {jt}
                  </option>
                ))}
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-platform" className="filter-label">
                Platform
              </label>
              <select
                id="explorer-platform"
                className="input-control"
                value={platform}
                onChange={(e) => {
                  setPlatform(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Tümü</option>
                {platformOptions.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div className="filter-field">
              <label htmlFor="explorer-sort" className="filter-label">
                Sıralama
              </label>
              <select
                id="explorer-sort"
                className="input-control"
                value={sort}
                onChange={(e) => {
                  setSort(e.target.value);
                  setPage(1);
                }}
              >
                {sortOptions.map((opt) => (
                  <option key={opt} value={opt}>
                    {SORT_LABELS[opt] ?? opt}
                  </option>
                ))}
              </select>
            </div>

            {tab === "expired" && (
              <div className="filter-field">
                <label htmlFor="explorer-days" className="filter-label">
                  Kapanış Aralığı
                </label>
                <select
                  id="explorer-days"
                  className="input-control"
                  value={days}
                  onChange={(e) => {
                    setDays(Number(e.target.value));
                    setPage(1);
                  }}
                >
                  <option value={7}>Son 7 gün</option>
                  <option value={14}>Son 14 gün</option>
                  <option value={30}>Son 30 gün</option>
                </select>
              </div>
            )}
          </aside>

          {/* Main Grid Area */}
          <div>
            {activeChips.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
                {activeChips.map((chip) => (
                  <button
                    key={chip.key}
                    type="button"
                    onClick={chip.clear}
                    className="badge badge--accent"
                    style={{
                      border: 0,
                      padding: "6px 11px",
                      gap: 6,
                      cursor: "pointer",
                      fontSize: 12.5,
                    }}
                  >
                    <span>{chip.label}</span>
                    <X size={13} />
                  </button>
                ))}
              </div>
            )}

            {hiddenCount > 0 && (
              <div className="hidden-jobs-bar" role="status">
                <span>
                  {hiddenCount} ilan gizlendi ·{" "}
                  <button
                    type="button"
                    className="hidden-jobs-bar__btn"
                    onClick={handleClearHiddenJobs}
                  >
                    Gizlenenleri geri getir
                  </button>
                </span>
              </div>
            )}

            {loading ? (
              <div className="jobs-grid">
                {Array.from({ length: 6 }).map((_, idx) => (
                  <div
                    key={idx}
                    className="job-card"
                    style={{ minHeight: 210, background: "var(--surface-alt)" }}
                  />
                ))}
              </div>
            ) : displayedJobs.length === 0 ? (
              <div
                style={{
                  background: "var(--surface)",
                  border: "1px dashed var(--line-strong)",
                  borderRadius: "var(--r-lg)",
                  padding: "48px 24px",
                  textAlign: "center",
                }}
              >
                <p style={{ fontSize: 16, fontWeight: 500 }}>
                  {tab === "saved" && savedEntries.length === 0
                    ? "Henüz kaydettiğiniz bir ilan yok."
                    : tab === "applied" && appliedEntries.length === 0
                    ? "Henüz başvurduğunuz bir ilan yok."
                    : tab === "saved"
                    ? "Seçili filtrelere uygun kayıtlı ilan bulunamadı."
                    : tab === "applied"
                    ? "Seçili filtrelere uygun başvurulan ilan bulunamadı."
                    : "Seçili filtrelere uygun ilan bulunamadı."}
                </p>
                <p className="muted" style={{ marginTop: 6, fontSize: 14 }}>
                  {tab === "saved" && savedEntries.length === 0
                    ? "İlan kartlarındaki kaydet simgesine basarak ilgilendiğiniz ilanları burada toplayabilirsiniz."
                    : tab === "applied" && appliedEntries.length === 0
                    ? "İlan kartlarında kaydet simgesinin altındaki onay ikonuna basarak başvurduklarınızı burada listeleyebilirsiniz."
                    : "Filtreleri temizleyip tekrar deneyebilirsiniz."}
                </p>
                {activeChips.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ marginTop: 16 }}
                    onClick={resetFilters}
                  >
                    Filtreleri temizle
                  </button>
                )}
              </div>
            ) : (
              <div className="jobs-grid">
                {displayedJobs.map((job) => (
                  <JobCard
                    key={job.id}
                    job={job}
                    selectedDepartment={department}
                    savedStatus={savedMap[job.id]?.status}
                    isApplied={Boolean(appliedMap[job.id])}
                    hasNote={Boolean(notesMap[job.id]?.trim())}
                    onOpenDetail={openDetail}
                    onToggleSave={handleToggleSave}
                    onToggleApplied={handleToggleApplied}
                    onHide={handleHideJob}
                  />
                ))}
              </div>
            )}

            {/* Pagination */}
            {tab !== "saved" && tab !== "applied" && totalPages > 1 && (
              <nav
                aria-label="Sayfalama"
                style={{
                  marginTop: 28,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: 14,
                }}
              >
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={page <= 1}
                  onClick={() => {
                    setPage((p) => Math.max(1, p - 1));
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                >
                  ← Önceki
                </button>
                <span className="mono muted" style={{ fontSize: 13.5 }}>
                  Sayfa {page} / {totalPages}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={!hasNext}
                  onClick={() => {
                    setPage((p) => p + 1);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                >
                  Sonraki →
                </button>
              </nav>
            )}
          </div>
        </div>
      </main>

      <footer className="app-footer">
        <div className="wrap app-footer__inner">
          <span>© 2026 Staj Radar</span>
          <div className="app-footer__links">
            <Link href="/gizlilik">Gizlilik</Link>
            <Link href="/kullanim-kosullari">Kullanım Koşulları</Link>
          </div>
        </div>
      </footer>

      {/* Detail Drawer */}
      <JobDetailDrawer
        job={selectedJob}
        detail={jobDetail}
        loading={detailLoading}
        error={detailError}
        savedStatus={selectedJob ? savedMap[selectedJob.id]?.status : undefined}
        isApplied={selectedJob ? Boolean(appliedMap[selectedJob.id]) : false}
        isHidden={selectedJob ? Boolean(hiddenMap[selectedJob.id]) : false}
        note={selectedJob ? notesMap[selectedJob.id] || "" : ""}
        onClose={closeDetail}
        onToggleSave={handleToggleSave}
        onToggleApplied={handleToggleApplied}
        onToggleHide={handleToggleHideFromDrawer}
        onChangeStatus={handleChangeStatus}
        onChangeNote={handleChangeNote}
      />

      {/* Account & Sync Modal */}
      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        user={authUser}
        syncStatus={syncStatus}
        syncError={syncError}
        lastSyncedAt={lastSyncedAt}
        onAuthSuccess={handleAuthSuccess}
        onSyncNow={handleSyncNow}
        onLogout={handleLogout}
      />

      {/* API Config Modal */}
      {apiModalOpen && (
        <div
          className="drawer-backdrop"
          style={{ justifyContent: "center", alignItems: "center", padding: 20 }}
          role="dialog"
          aria-modal="true"
          aria-label="API Sunucu Ayarları"
          onClick={(e) => {
            if (e.target === e.currentTarget) setApiModalOpen(false);
          }}
        >
          <div
            style={{
              width: "min(440px, 100%)",
              background: "var(--surface)",
              border: "1px solid var(--line-strong)",
              borderRadius: "var(--r-lg)",
              padding: 24,
              boxShadow: "var(--shadow-lg)",
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <h2 style={{ fontFamily: "var(--font-display)", fontSize: 20, fontWeight: 500 }}>
                API Sunucu Adresi
              </h2>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setApiModalOpen(false)}
                aria-label="Kapat"
              >
                <X size={18} />
              </button>
            </div>

            <p className="muted" style={{ fontSize: 14 }}>
              FastAPI backend servisinizin adresini girin. Varsayılan adres:{" "}
              <code className="mono">http://127.0.0.1:8000</code>
            </p>

            <input
              type="url"
              className="input-control mono"
              value={apiUrlInput}
              onChange={(e) => setApiUrlInput(e.target.value)}
              placeholder="http://127.0.0.1:8000"
            />

            {apiUrlStatus && (
              <p style={{ fontSize: 13.5, color: "var(--accent)", fontWeight: 500 }}>
                {apiUrlStatus}
              </p>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setApiUrlInput(getDefaultApiUrl())}
              >
                Varsayılana dön
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleSaveApiConfig}
              >
                Test et ve kaydet
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
