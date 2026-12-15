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
import { useBookmarks } from "@/context/BookmarksContext";
import { createInitialFilters } from "@/services/filters";
import {
  buildFiltersSummary,
  DeadlineReminder,
  DEFAULT_NOTIFICATION_PREFS,
  getUpcomingDeadlineReminders,
  loadNotificationPrefs,
  NotificationPrefs,
  requestNotificationToken,
  saveNotificationPrefs,
  syncNotificationSubscription,
  unsubscribeNotifications,
} from "@/services/notifications";
import type { FilterState } from "@/types/job";

interface NotificationsContextValue {
  prefs: NotificationPrefs;
  upcomingReminders: DeadlineReminder[];
  syncing: boolean;
  syncError: string | null;
  enableNotifications: (filters?: FilterState) => Promise<void>;
  disableNotifications: () => Promise<void>;
  updatePrefs: (patch: Partial<NotificationPrefs>, filters?: FilterState) => Promise<void>;
  dismissPrompt: () => void;
  syncWithFilters: (filters: FilterState) => Promise<void>;
}

const NotificationsContext = createContext<NotificationsContextValue | null>(null);

export function NotificationsProvider({ children }: { children: React.ReactNode }) {
  const { apiUrl, previewMode } = useAppConfig();
  const { savedMap, appliedMap } = useBookmarks();

  const [prefs, setPrefs] = useState<NotificationPrefs>(DEFAULT_NOTIFICATION_PREFS);
  const prefsRef = useRef<NotificationPrefs>(DEFAULT_NOTIFICATION_PREFS);
  prefsRef.current = prefs;

  const lastFiltersRef = useRef<FilterState>(createInitialFilters("active"));
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);

  useEffect(() => {
    loadNotificationPrefs().then((loaded) => {
      prefsRef.current = loaded;
      setPrefs(loaded);
    });
  }, []);

  const persist = useCallback((next: NotificationPrefs) => {
    prefsRef.current = next;
    setPrefs(next);
    saveNotificationPrefs(next).catch(() => {});
  }, []);

  const upcomingReminders = useMemo(
    () => getUpcomingDeadlineReminders(savedMap, appliedMap),
    [savedMap, appliedMap]
  );

  const enableNotifications = useCallback(
    async (filters?: FilterState) => {
      Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      const effectiveFilters = filters ?? lastFiltersRef.current;
      if (filters) {
        lastFiltersRef.current = filters;
      }

      setSyncing(true);
      setSyncError(null);
      try {
        const token = prefsRef.current.expoPushToken || (await requestNotificationToken());
        const nextPrefs: NotificationPrefs = {
          ...prefsRef.current,
          enabled: true,
          newJobAlerts: true,
          promptDismissed: true,
          expoPushToken: token,
          syncedFiltersSummary: buildFiltersSummary(effectiveFilters),
        };
        persist(nextPrefs);

        if (!previewMode) {
          await syncNotificationSubscription(apiUrl, token, nextPrefs, effectiveFilters);
        }
      } catch {
        setSyncError("Tercihler kaydedildi ancak sunucuyla senkronize edilemedi.");
      } finally {
        setSyncing(false);
      }
    },
    [apiUrl, persist, previewMode]
  );

  const disableNotifications = useCallback(async () => {
    Haptics.selectionAsync().catch(() => {});
    const token = prefsRef.current.expoPushToken;
    const nextPrefs: NotificationPrefs = {
      ...prefsRef.current,
      enabled: false,
      newJobAlerts: false,
    };
    persist(nextPrefs);

    if (previewMode || !token) {
      setSyncError(null);
      return;
    }

    setSyncing(true);
    setSyncError(null);
    try {
      await unsubscribeNotifications(apiUrl, token);
    } catch {
      setSyncError("Bildirimler cihazda kapatıldı ancak sunucu kaydı silinemedi.");
    } finally {
      setSyncing(false);
    }
  }, [apiUrl, persist, previewMode]);

  const updatePrefs = useCallback(
    async (patch: Partial<NotificationPrefs>, filters?: FilterState) => {
      const effectiveFilters = filters ?? lastFiltersRef.current;
      if (filters) {
        lastFiltersRef.current = filters;
      }

      const nextPrefs: NotificationPrefs = {
        ...prefsRef.current,
        ...patch,
        syncedFiltersSummary: filters
          ? buildFiltersSummary(filters)
          : prefsRef.current.syncedFiltersSummary,
      };
      persist(nextPrefs);

      const shouldSyncBackend =
        !previewMode &&
        Boolean(nextPrefs.expoPushToken) &&
        (patch.enabled !== undefined || patch.newJobAlerts !== undefined);

      if (!shouldSyncBackend || !nextPrefs.expoPushToken) {
        return;
      }

      setSyncing(true);
      setSyncError(null);
      try {
        await syncNotificationSubscription(
          apiUrl,
          nextPrefs.expoPushToken,
          nextPrefs,
          effectiveFilters
        );
      } catch {
        setSyncError("Bildirim ayarları sunucuyla senkronize edilemedi.");
      } finally {
        setSyncing(false);
      }
    },
    [apiUrl, persist, previewMode]
  );

  const dismissPrompt = useCallback(() => {
    persist({
      ...prefsRef.current,
      promptDismissed: true,
    });
  }, [persist]);

  const syncWithFilters = useCallback(
    async (filters: FilterState) => {
      lastFiltersRef.current = filters;
      if (!prefsRef.current.enabled || !prefsRef.current.newJobAlerts) {
        return;
      }

      const summary = buildFiltersSummary(filters);
      const token = prefsRef.current.expoPushToken || (await requestNotificationToken());
      const nextPrefs: NotificationPrefs = {
        ...prefsRef.current,
        expoPushToken: token,
        syncedFiltersSummary: summary,
      };
      persist(nextPrefs);

      if (previewMode) {
        return;
      }

      setSyncing(true);
      setSyncError(null);
      try {
        await syncNotificationSubscription(apiUrl, token, nextPrefs, filters);
      } catch {
        setSyncError("Filtre tercihleri sunucuyla senkronize edilemedi.");
      } finally {
        setSyncing(false);
      }
    },
    [apiUrl, persist, previewMode]
  );

  const value = useMemo<NotificationsContextValue>(
    () => ({
      prefs,
      upcomingReminders,
      syncing,
      syncError,
      enableNotifications,
      disableNotifications,
      updatePrefs,
      dismissPrompt,
      syncWithFilters,
    }),
    [
      prefs,
      upcomingReminders,
      syncing,
      syncError,
      enableNotifications,
      disableNotifications,
      updatePrefs,
      dismissPrompt,
      syncWithFilters,
    ]
  );

  return (
    <NotificationsContext.Provider value={value}>{children}</NotificationsContext.Provider>
  );
}

export function useNotifications(): NotificationsContextValue {
  const ctx = useContext(NotificationsContext);
  if (!ctx) throw new Error("useNotifications must be used inside NotificationsProvider");
  return ctx;
}
