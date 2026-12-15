import AsyncStorage from "@react-native-async-storage/async-storage";
import type { FilterState, JobSummary, SavedJobEntry } from "@/types/job";

export const NOTIFICATION_PREFS_STORAGE_KEY = "staj-radar-mobile-notifications";
const DEVICE_TOKEN_STORAGE_KEY = "staj-radar-mobile-push-token";
const REQUEST_TIMEOUT_MS = 8000;

export interface NotificationPrefs {
  enabled: boolean;
  newJobAlerts: boolean;
  deadlineReminders: boolean;
  promptDismissed: boolean;
  expoPushToken: string | null;
  syncedFiltersSummary: string | null;
}

export const DEFAULT_NOTIFICATION_PREFS: NotificationPrefs = {
  enabled: false,
  newJobAlerts: true,
  deadlineReminders: true,
  promptDismissed: false,
  expoPushToken: null,
  syncedFiltersSummary: null,
};

export interface DeadlineReminder {
  job: JobSummary;
  daysLeft: number;
  urgencyLabel: string;
  deadlineDate: string;
}

export interface PushSubscriptionStatusResponse {
  ok?: boolean;
  subscribed?: boolean;
  token: string;
  enabled: boolean;
  department: string | null;
  city: string | null;
  include_nationwide: boolean;
  work_model: string | null;
  job_type: string | null;
  platform: string | null;
}

function parseDmyCalendarDaysLeft(raw: string | null | undefined, nowMs?: number): number | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  const match = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(trimmed);
  if (!match) return null;

  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const targetUtc = Date.UTC(year, month - 1, day);
  const check = new Date(targetUtc);
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day
  ) {
    return null;
  }

  const now = new Date(nowMs ?? Date.now());
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((targetUtc - todayUtc) / 86_400_000);
}

function formatUrgencyLabel(daysLeft: number): string {
  if (daysLeft <= 0) return "Bugün son gün";
  if (daysLeft === 1) return "Son 24 saat";
  return `${daysLeft} gün kaldı`;
}

/**
 * Kaydedilmiş ancak henüz başvurulmamış, aktif ve son başvurusuna 0–2 gün kalmış
 * ilanları en acilden başlayarak sıralı şekilde döndürür.
 */
export function getUpcomingDeadlineReminders(
  savedMap: Record<number, SavedJobEntry>,
  appliedMap: Record<number, SavedJobEntry>,
  nowMs?: number
): DeadlineReminder[] {
  const reminders: DeadlineReminder[] = [];

  for (const entry of Object.values(savedMap)) {
    if (!entry?.job?.is_active) continue;
    if (appliedMap[entry.job.id]) continue;
    if (entry.status !== "saved") continue;

    const deadlineStr = entry.job.application_deadline;
    const daysLeft = parseDmyCalendarDaysLeft(deadlineStr, nowMs);
    if (daysLeft === null || daysLeft < 0 || daysLeft > 2) continue;

    reminders.push({
      job: entry.job,
      daysLeft,
      urgencyLabel: formatUrgencyLabel(daysLeft),
      deadlineDate: deadlineStr!.trim(),
    });
  }

  reminders.sort((a, b) => (a.daysLeft !== b.daysLeft ? a.daysLeft - b.daysLeft : a.job.id - b.job.id));
  return reminders;
}

export function buildFiltersSummary(filters: FilterState): string {
  const parts: string[] = [];
  if (filters.department) parts.push(filters.department);
  if (filters.city.trim()) {
    parts.push(
      filters.includeNationwide
        ? `${filters.city.trim()} (+Tüm Türkiye)`
        : filters.city.trim()
    );
  }
  if (filters.workModel) parts.push(filters.workModel);
  if (filters.jobType) parts.push(filters.jobType);
  if (filters.platform) parts.push(filters.platform);

  return parts.length > 0 ? parts.join(" · ") : "Tüm aktif staj ilanları";
}

export async function loadNotificationPrefs(): Promise<NotificationPrefs> {
  try {
    const raw = await AsyncStorage.getItem(NOTIFICATION_PREFS_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_NOTIFICATION_PREFS };
    const parsed = JSON.parse(raw) as Partial<NotificationPrefs>;
    return {
      ...DEFAULT_NOTIFICATION_PREFS,
      ...parsed,
    };
  } catch {
    return { ...DEFAULT_NOTIFICATION_PREFS };
  }
}

export async function saveNotificationPrefs(prefs: NotificationPrefs): Promise<void> {
  await AsyncStorage.setItem(NOTIFICATION_PREFS_STORAGE_KEY, JSON.stringify(prefs)).catch(() => {});
}

type OptionalExpoNotifications = {
  getPermissionsAsync?: () => Promise<{ status: string }>;
  requestPermissionsAsync?: () => Promise<{ status: string }>;
  getExpoPushTokenAsync?: () => Promise<{ data?: string }>;
};

declare const require: ((id: string) => OptionalExpoNotifications) | undefined;

async function tryGetExpoNativePushToken(): Promise<string | null> {
  try {
    if (typeof require !== "function") {
      return null;
    }
    const modName = ["expo", "notifications"].join("-");
    const expoNotif = require(modName);
    if (!expoNotif?.getPermissionsAsync || !expoNotif?.getExpoPushTokenAsync) {
      return null;
    }
    let status = (await expoNotif.getPermissionsAsync()).status;
    if (status !== "granted" && expoNotif.requestPermissionsAsync) {
      status = (await expoNotif.requestPermissionsAsync()).status;
    }
    if (status !== "granted") {
      return null;
    }
    const tokenRes = await expoNotif.getExpoPushTokenAsync();
    const token = tokenRes?.data?.trim();
    return token || null;
  } catch {
    return null;
  }
}

/**
 * Cihaz için kalıcı Expo push token döndürür.
 * expo-notifications kuruluysa yerel izni ister; aksi halde kalıcı yerel cihaz token'ı üretir.
 */
export async function requestNotificationToken(): Promise<string> {
  const nativeToken = await tryGetExpoNativePushToken();
  if (nativeToken) {
    await AsyncStorage.setItem(DEVICE_TOKEN_STORAGE_KEY, nativeToken).catch(() => {});
    return nativeToken;
  }

  try {
    const existing = await AsyncStorage.getItem(DEVICE_TOKEN_STORAGE_KEY);
    if (existing && existing.trim().length >= 8) {
      return existing.trim();
    }
  } catch {
    // Ignore storage read failure
  }

  const randomPart = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
  const localToken = `ExponentPushToken[local-${randomPart}]`;
  await AsyncStorage.setItem(DEVICE_TOKEN_STORAGE_KEY, localToken).catch(() => {});
  return localToken;
}

export async function syncNotificationSubscription(
  apiUrl: string,
  token: string,
  prefs: NotificationPrefs,
  filters: FilterState
): Promise<PushSubscriptionStatusResponse> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const cleanBase = apiUrl.replace(/\/+$/, "");
    const resp = await fetch(`${cleanBase}/notifications/subscribe`, {
      method: "POST",
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        token,
        enabled: prefs.enabled && prefs.newJobAlerts,
        department: filters.department || null,
        city: filters.city.trim() || null,
        include_nationwide: filters.includeNationwide,
        work_model: filters.workModel || null,
        job_type: filters.jobType || null,
        platform: filters.platform || null,
      }),
    });
    if (!resp.ok) {
      throw new Error(`Bildirim kaydı başarısız (HTTP ${resp.status})`);
    }
    return (await resp.json()) as PushSubscriptionStatusResponse;
  } finally {
    clearTimeout(timeout);
  }
}

export async function unsubscribeNotifications(
  apiUrl: string,
  token: string
): Promise<{ ok: boolean; deleted: boolean }> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const cleanBase = apiUrl.replace(/\/+$/, "");
    const resp = await fetch(
      `${cleanBase}/notifications/subscribe?token=${encodeURIComponent(token)}`,
      {
        method: "DELETE",
        signal: controller.signal,
        headers: { Accept: "application/json" },
      }
    );
    if (!resp.ok) {
      throw new Error(`Bildirim iptali başarısız (HTTP ${resp.status})`);
    }
    return (await resp.json()) as { ok: boolean; deleted: boolean };
  } finally {
    clearTimeout(timeout);
  }
}
