import AsyncStorage from "@react-native-async-storage/async-storage";
import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import { getDefaultMobileApiUrl } from "@/services/api";

interface AppConfigContextValue {
  apiUrl: string;
  previewMode: boolean;
  setApiUrl: (nextUrl: string) => void;
  setPreviewMode: (enabled: boolean) => void;
  resetApiUrl: () => void;
}

const API_URL_KEY = "staj-radar-mobile-api-url";
const PREVIEW_KEY = "staj-radar-mobile-preview";

const AppConfigContext = createContext<AppConfigContextValue | null>(null);

export function AppConfigProvider({ children }: { children: React.ReactNode }) {
  const [apiUrl, setApiUrlState] = useState<string>(getDefaultMobileApiUrl());
  const [previewMode, setPreviewModeState] = useState<boolean>(false);

  useEffect(() => {
    Promise.all([AsyncStorage.getItem(API_URL_KEY), AsyncStorage.getItem(PREVIEW_KEY)])
      .then(([savedUrl, savedPreview]) => {
        if (savedUrl) setApiUrlState(savedUrl);
        if (savedPreview === "true") setPreviewModeState(true);
      })
      .catch(() => {});
  }, []);

  const setApiUrl = (nextUrl: string) => {
    const cleaned = nextUrl.trim().replace(/\/+$/, "") || getDefaultMobileApiUrl();
    setApiUrlState(cleaned);
    AsyncStorage.setItem(API_URL_KEY, cleaned).catch(() => {});
  };

  const resetApiUrl = () => {
    const def = getDefaultMobileApiUrl();
    setApiUrlState(def);
    AsyncStorage.removeItem(API_URL_KEY).catch(() => {});
  };

  const setPreviewMode = (enabled: boolean) => {
    setPreviewModeState(enabled);
    AsyncStorage.setItem(PREVIEW_KEY, String(enabled)).catch(() => {});
  };

  const value = useMemo(
    () => ({
      apiUrl,
      previewMode,
      setApiUrl,
      setPreviewMode,
      resetApiUrl,
    }),
    [apiUrl, previewMode]
  );

  return <AppConfigContext.Provider value={value}>{children}</AppConfigContext.Provider>;
}

export function useAppConfig(): AppConfigContextValue {
  const ctx = useContext(AppConfigContext);
  if (!ctx) throw new Error("useAppConfig must be used inside AppConfigProvider");
  return ctx;
}
