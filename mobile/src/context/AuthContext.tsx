import AsyncStorage from "@react-native-async-storage/async-storage";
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
import {
  AuthApiError,
  AuthUser,
  fetchCurrentUser,
  loginAccount,
  logoutAccount,
  registerAccount,
} from "@/services/auth";

export const AUTH_TOKEN_STORAGE_KEY = "staj-radar-auth-token";
const API_URL_STORAGE_KEY = "staj-radar-mobile-api-url";

export interface SyncStatePatch {
  syncing?: boolean;
  lastSyncedAt?: string | null;
  error?: string | null;
}

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  loading: boolean;
  syncing: boolean;
  lastSyncedAt: string | null;
  error: string | null;
  clearError: () => void;
  login: (email: string, password: string) => Promise<boolean>;
  register: (email: string, password: string, displayName?: string) => Promise<boolean>;
  logout: () => Promise<void>;
  setSyncState: (patch: SyncStatePatch) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function formatAuthError(err: unknown, fallback: string): string {
  if (err instanceof Error && err.message.trim()) {
    return err.message.trim();
  }
  return fallback;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const { apiUrl } = useAppConfig();
  const apiUrlRef = useRef(apiUrl);
  apiUrlRef.current = apiUrl;

  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const tokenRef = useRef<string | null>(null);
  tokenRef.current = token;

  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      AsyncStorage.getItem(AUTH_TOKEN_STORAGE_KEY).catch(() => null),
      AsyncStorage.getItem(API_URL_STORAGE_KEY).catch(() => null),
    ])
      .then(async ([storedToken, storedApiUrl]) => {
        if (!active) return;
        if (!storedToken) {
          return;
        }
        const bootApiUrl = storedApiUrl?.trim().replace(/\/+$/, "") || apiUrlRef.current;
        try {
          const me = await fetchCurrentUser(bootApiUrl, storedToken);
          if (!active) return;
          setToken(storedToken);
          setUser(me);
        } catch (err) {
          if (!active) return;
          if (err instanceof AuthApiError && err.status === 401) {
            AsyncStorage.removeItem(AUTH_TOKEN_STORAGE_KEY).catch(() => {});
          }
          setToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const setSyncState = useCallback((patch: SyncStatePatch) => {
    if (patch.syncing !== undefined) {
      setSyncing(patch.syncing);
    }
    if (patch.lastSyncedAt !== undefined) {
      setLastSyncedAt(patch.lastSyncedAt);
    }
    if (patch.error !== undefined) {
      setError(patch.error);
    }
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<boolean> => {
    setError(null);
    setLoading(true);
    try {
      const resp = await loginAccount(apiUrlRef.current, { email, password });
      await AsyncStorage.setItem(AUTH_TOKEN_STORAGE_KEY, resp.token).catch(() => {});
      setToken(resp.token);
      setUser(resp.user);
      setLastSyncedAt(null);
      return true;
    } catch (err) {
      setError(formatAuthError(err, "Giriş yapılamadı. Lütfen tekrar deneyin."));
      return false;
    } finally {
      setLoading(false);
    }
  }, []);

  const register = useCallback(
    async (email: string, password: string, displayName?: string): Promise<boolean> => {
      setError(null);
      setLoading(true);
      try {
        const resp = await registerAccount(apiUrlRef.current, {
          email,
          password,
          display_name: displayName,
        });
        await AsyncStorage.setItem(AUTH_TOKEN_STORAGE_KEY, resp.token).catch(() => {});
        setToken(resp.token);
        setUser(resp.user);
        setLastSyncedAt(null);
        return true;
      } catch (err) {
        setError(formatAuthError(err, "Hesap oluşturulamadı. Lütfen tekrar deneyin."));
        return false;
      } finally {
        setLoading(false);
      }
    },
    []
  );

  const logout = useCallback(async () => {
    const activeToken = tokenRef.current;
    setError(null);
    setSyncing(false);
    setLastSyncedAt(null);
    setToken(null);
    setUser(null);
    await AsyncStorage.removeItem(AUTH_TOKEN_STORAGE_KEY).catch(() => {});
    if (activeToken) {
      await logoutAccount(apiUrlRef.current, activeToken).catch(() => {});
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      loading,
      syncing,
      lastSyncedAt,
      error,
      clearError,
      login,
      register,
      logout,
      setSyncState,
    }),
    [user, token, loading, syncing, lastSyncedAt, error, clearError, login, register, logout, setSyncState]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
