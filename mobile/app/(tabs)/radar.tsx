import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { BrandMark } from "@/components/BrandMark";
import { useAppConfig } from "@/context/AppConfigContext";
import { useAuth } from "@/context/AuthContext";
import { useBookmarks } from "@/context/BookmarksContext";
import { useNotifications } from "@/context/NotificationsContext";
import { fetchCategories, fetchHealth } from "@/services/api";
import { GRADE_LEVEL_OPTIONS, isValidTurkishPhone } from "@/services/auth";
import { SAMPLE_CATEGORIES, SAMPLE_HEALTH } from "@/services/sampleData";
import { RADIUS, SPACING } from "@/theme/tokens";
import { ThemeMode, useTheme } from "@/theme/ThemeContext";
import { CategoryItem, HealthResponse } from "@/types/job";

const THEME_MODES: { value: ThemeMode; label: string }[] = [
  { value: "light", label: "Açık" },
  { value: "dark", label: "Koyu" },
  { value: "system", label: "Sistem" },
];

export default function RadarScreen() {
  const { colors, mode, setMode } = useTheme();
  const { apiUrl, previewMode, setApiUrl, resetApiUrl, setPreviewMode } = useAppConfig();
  const {
    user,
    loading: authLoading,
    syncing: authSyncing,
    lastSyncedAt,
    error: authError,
    clearError: clearAuthError,
    login,
    register,
    logout,
  } = useAuth();
  const { syncNow } = useBookmarks();
  const {
    prefs,
    upcomingReminders,
    syncing,
    syncError,
    enableNotifications,
    disableNotifications,
    updatePrefs,
  } = useNotifications();

  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [displayNameDraft, setDisplayNameDraft] = useState("");
  const [emailDraft, setEmailDraft] = useState("");
  const [phoneDraft, setPhoneDraft] = useState("");
  const [universityDraft, setUniversityDraft] = useState("");
  const [departmentDraft, setDepartmentDraft] = useState("");
  const [gradeLevelDraft, setGradeLevelDraft] = useState("");
  const [cityDraft, setCityDraft] = useState("");
  const [passwordDraft, setPasswordDraft] = useState("");
  const [localAuthError, setLocalAuthError] = useState<string | null>(null);
  const [authSubmitting, setAuthSubmitting] = useState(false);

  const [urlDraft, setUrlDraft] = useState(apiUrl);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [categories, setCategories] = useState<CategoryItem[]>([]);

  useEffect(() => {
    setUrlDraft(apiUrl);
  }, [apiUrl]);

  const refreshStats = useCallback(async () => {
    if (previewMode) {
      setHealth(SAMPLE_HEALTH);
      setCategories(SAMPLE_CATEGORIES.categories);
      return;
    }
    try {
      const [h, c] = await Promise.all([fetchHealth(apiUrl), fetchCategories(apiUrl)]);
      setHealth(h);
      setCategories(c.categories);
    } catch {
      setHealth(null);
    }
  }, [apiUrl, previewMode]);

  useEffect(() => {
    refreshStats();
  }, [refreshStats]);

  const handleTestAndSave = async () => {
    const clean = urlDraft.trim().replace(/\/+$/, "");
    if (!clean) return;
    setTesting(true);
    setTestResult(null);
    try {
      const h = await fetchHealth(clean);
      setApiUrl(clean);
      setPreviewMode(false);
      setHealth(h);
      setTestResult({ ok: true, text: `Bağlandı (${h.active_jobs} aktif ilan).` });
    } catch {
      setTestResult({
        ok: false,
        text: "Yanıt alınamadı. Bilgisayarınızın yerel IP adresini ve --host 0.0.0.0 bayrağını kontrol edin.",
      });
    } finally {
      setTesting(false);
    }
  };

  const clearAuthFieldErrors = () => {
    if (localAuthError) setLocalAuthError(null);
    if (authError) clearAuthError();
  };

  const handleAuthSubmit = async () => {
    const cleanEmail = emailDraft.trim();
    if (authMode === "register") {
      const cleanName = displayNameDraft.trim();
      const cleanPhone = phoneDraft.trim();
      const cleanUniversity = universityDraft.trim();
      const cleanDepartment = departmentDraft.trim();
      const cleanGradeLevel = gradeLevelDraft.trim();
      const cleanCity = cityDraft.trim();

      if (!cleanName) {
        setLocalAuthError("Lütfen ad soyad bilginizi girin.");
        return;
      }
      if (!cleanEmail || !cleanEmail.includes("@")) {
        setLocalAuthError("Lütfen geçerli bir e-posta adresi girin.");
        return;
      }
      if (!cleanPhone) {
        setLocalAuthError("Lütfen telefon numaranızı girin.");
        return;
      }
      if (!isValidTurkishPhone(cleanPhone)) {
        setLocalAuthError(
          "Lütfen geçerli bir Türkiye cep telefonu numarası girin (ör. 05XX XXX XX XX)."
        );
        return;
      }
      if (!cleanUniversity) {
        setLocalAuthError("Lütfen üniversite bilginizi girin.");
        return;
      }
      if (!cleanDepartment) {
        setLocalAuthError("Lütfen bölüm bilginizi girin.");
        return;
      }
      if (!cleanGradeLevel) {
        setLocalAuthError("Lütfen sınıf / durumunuzu seçin.");
        return;
      }
      if (!cleanCity) {
        setLocalAuthError("Lütfen şehir bilginizi girin.");
        return;
      }
      if (passwordDraft.length < 6) {
        setLocalAuthError("Şifre en az 6 karakter olmalıdır.");
        return;
      }

      setLocalAuthError(null);
      clearAuthError();
      setAuthSubmitting(true);
      try {
        const ok = await register({
          display_name: cleanName,
          email: cleanEmail,
          phone: cleanPhone,
          university: cleanUniversity,
          department: cleanDepartment,
          grade_level: cleanGradeLevel,
          city: cleanCity,
          password: passwordDraft,
        });
        if (ok) {
          setDisplayNameDraft("");
          setEmailDraft("");
          setPhoneDraft("");
          setUniversityDraft("");
          setDepartmentDraft("");
          setGradeLevelDraft("");
          setCityDraft("");
          setPasswordDraft("");
        }
      } finally {
        setAuthSubmitting(false);
      }
      return;
    }

    if (!cleanEmail || !cleanEmail.includes("@")) {
      setLocalAuthError("Lütfen geçerli bir e-posta adresi girin.");
      return;
    }
    if (passwordDraft.length < 6) {
      setLocalAuthError("Şifre en az 6 karakter olmalıdır.");
      return;
    }

    setLocalAuthError(null);
    clearAuthError();
    setAuthSubmitting(true);
    try {
      const ok = await login(cleanEmail, passwordDraft);
      if (ok) {
        setPasswordDraft("");
      }
    } finally {
      setAuthSubmitting(false);
    }
  };

  const handleLogout = async () => {
    setLocalAuthError(null);
    clearAuthError();
    await logout();
  };

  const formatSyncTime = (iso: string | null): string | null => {
    if (!iso) return null;
    const d = new Date(iso);
    if (!Number.isFinite(d.getTime())) return null;
    return d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  };

  const visibleAuthError = localAuthError || authError;
  const syncTimeLabel = formatSyncTime(lastSyncedAt);
  const profileSummary = user
    ? [user.university, user.department, user.grade_level, user.city]
        .filter((part): part is string => Boolean(part && part.trim()))
        .join(" • ")
    : "";

  const maxCat = Math.max(1, ...categories.map((c) => c.count));

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: colors.bg }]} edges={["top"]}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.headerRow}>
          <BrandMark size={34} />
          <View>
            <Text style={[styles.title, { color: colors.ink }]}>Radar & Ayarlar</Text>
            <Text style={[styles.sub, { color: colors.muted }]}>
              Canlı sistem durumu, tema ve API bağlantısı
            </Text>
          </View>
        </View>

        {/* Health Summary */}
        <View style={styles.statsGrid}>
          <View style={[styles.statCard, { backgroundColor: colors.surface, borderColor: colors.line }]}>
            <Text style={[styles.statLabel, { color: colors.muted }]}>Aktif İlan</Text>
            <Text style={[styles.statValue, { color: colors.accent }]}>
              {health ? health.active_jobs : "-"}
            </Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: colors.surface, borderColor: colors.line }]}>
            <Text style={[styles.statLabel, { color: colors.muted }]}>Geçmiş</Text>
            <Text style={[styles.statValue, { color: colors.ink }]}>
              {health ? health.expired_jobs : "-"}
            </Text>
          </View>
        </View>

        {/* Account & Cross-Device Sync */}
        <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <Text style={[styles.cardTitle, { color: colors.ink }]}>
            Hesap ve Cihazlar Arası Eşitleme
          </Text>

          {user ? (
            <>
              <View
                style={[
                  styles.filterSummaryBox,
                  { backgroundColor: colors.surfaceAlt, borderColor: colors.line },
                ]}
              >
                {user.display_name ? (
                  <Text style={{ color: colors.ink, fontSize: 14.5, fontWeight: "700" }}>
                    {user.display_name}
                  </Text>
                ) : null}
                <Text style={{ color: colors.muted, fontSize: 13, fontWeight: "500" }}>
                  {user.email}
                </Text>
                {user.phone ? (
                  <Text style={{ color: colors.muted, fontSize: 12.5, fontWeight: "500" }}>
                    {user.phone}
                  </Text>
                ) : null}
                {profileSummary ? (
                  <Text style={{ color: colors.ink, fontSize: 12.5, fontWeight: "500" }}>
                    {profileSummary}
                  </Text>
                ) : null}
                <View style={styles.syncStatusRow}>
                  <View
                    style={[
                      styles.syncDot,
                      {
                        backgroundColor: authSyncing ? colors.warnInk : colors.successInk,
                      },
                    ]}
                  />
                  <Text
                    style={{
                      color: authSyncing ? colors.warnInk : colors.successInk,
                      fontSize: 12.5,
                      fontWeight: "600",
                    }}
                  >
                    {authSyncing
                      ? "Eşitleniyor..."
                      : syncTimeLabel
                        ? `Eşitlendi · ${syncTimeLabel}`
                        : "Eşitlendi"}
                  </Text>
                </View>
              </View>

              {visibleAuthError ? (
                <View
                  style={[
                    styles.errorBox,
                    { backgroundColor: colors.dangerBg, borderColor: colors.dangerInk },
                  ]}
                >
                  <Text style={{ color: colors.dangerInk, fontSize: 12.5, fontWeight: "600" }}>
                    {visibleAuthError}
                  </Text>
                </View>
              ) : null}

              <View style={styles.btnRow}>
                <Pressable
                  onPress={syncNow}
                  disabled={authSyncing}
                  style={[styles.btn, { backgroundColor: colors.accent, flex: 1.4 }]}
                >
                  {authSyncing ? (
                    <ActivityIndicator color={colors.accentInk} />
                  ) : (
                    <Text style={{ color: colors.accentInk, fontWeight: "600" }}>
                      Şimdi Eşitle
                    </Text>
                  )}
                </Pressable>
                <Pressable
                  onPress={handleLogout}
                  disabled={authLoading}
                  style={[styles.btn, { borderColor: colors.lineStrong, borderWidth: 1 }]}
                >
                  <Text style={{ color: colors.ink, fontWeight: "600" }}>Çıkış Yap</Text>
                </Pressable>
              </View>
            </>
          ) : (
            <>
              <Text style={{ color: colors.muted, fontSize: 13, lineHeight: 19 }}>
                Kaydettiğiniz ilanları, başvuruları, notları ve gizlenen ilanları tüm cihazlarınızda eşitleyin.
              </Text>

              <View style={styles.themeRow}>
                {(
                  [
                    { value: "login", label: "Giriş Yap" },
                    { value: "register", label: "Kayıt Ol" },
                  ] as const
                ).map((tab) => {
                  const active = authMode === tab.value;
                  return (
                    <Pressable
                      key={tab.value}
                      onPress={() => {
                        setAuthMode(tab.value);
                        setLocalAuthError(null);
                        clearAuthError();
                      }}
                      style={[
                        styles.themeBtn,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text
                        style={{
                          color: active ? colors.accentInk : colors.ink,
                          fontWeight: "600",
                          fontSize: 13.5,
                        }}
                      >
                        {tab.label}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>

              <View style={{ gap: 10 }}>
                {authMode === "register" ? (
                  <>
                    <View style={{ gap: 4 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>
                        Ad Soyad
                      </Text>
                      <TextInput
                        value={displayNameDraft}
                        onChangeText={(text) => {
                          setDisplayNameDraft(text);
                          clearAuthFieldErrors();
                        }}
                        autoCapitalize="words"
                        placeholder="Ad Soyad"
                        placeholderTextColor={colors.muted}
                        style={[
                          styles.input,
                          {
                            backgroundColor: colors.bg,
                            borderColor: colors.lineStrong,
                            color: colors.ink,
                          },
                        ]}
                      />
                    </View>

                    <View style={{ gap: 4 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>E-posta</Text>
                      <TextInput
                        value={emailDraft}
                        onChangeText={(text) => {
                          setEmailDraft(text);
                          clearAuthFieldErrors();
                        }}
                        keyboardType="email-address"
                        autoCapitalize="none"
                        autoCorrect={false}
                        placeholder="ornek@email.com"
                        placeholderTextColor={colors.muted}
                        style={[
                          styles.input,
                          {
                            backgroundColor: colors.bg,
                            borderColor: colors.lineStrong,
                            color: colors.ink,
                          },
                        ]}
                      />
                    </View>

                    <View style={{ gap: 4 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>
                        Telefon Numarası
                      </Text>
                      <TextInput
                        value={phoneDraft}
                        onChangeText={(text) => {
                          setPhoneDraft(text);
                          clearAuthFieldErrors();
                        }}
                        keyboardType="phone-pad"
                        autoCapitalize="none"
                        autoCorrect={false}
                        placeholder="05XX XXX XX XX"
                        placeholderTextColor={colors.muted}
                        style={[
                          styles.input,
                          {
                            backgroundColor: colors.bg,
                            borderColor: colors.lineStrong,
                            color: colors.ink,
                          },
                        ]}
                      />
                      <Text style={[styles.fieldHint, { color: colors.muted }]}>
                        İleride SMS bildirimleri için kullanılacaktır.
                      </Text>
                    </View>

                    <View style={{ gap: 4 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>
                        Üniversite
                      </Text>
                      <TextInput
                        value={universityDraft}
                        onChangeText={(text) => {
                          setUniversityDraft(text);
                          clearAuthFieldErrors();
                        }}
                        autoCapitalize="words"
                        placeholder="Üniversite adı"
                        placeholderTextColor={colors.muted}
                        style={[
                          styles.input,
                          {
                            backgroundColor: colors.bg,
                            borderColor: colors.lineStrong,
                            color: colors.ink,
                          },
                        ]}
                      />
                    </View>

                    <View style={{ gap: 4 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>Bölüm</Text>
                      <TextInput
                        value={departmentDraft}
                        onChangeText={(text) => {
                          setDepartmentDraft(text);
                          clearAuthFieldErrors();
                        }}
                        autoCapitalize="words"
                        placeholder="Bölüm adı"
                        placeholderTextColor={colors.muted}
                        style={[
                          styles.input,
                          {
                            backgroundColor: colors.bg,
                            borderColor: colors.lineStrong,
                            color: colors.ink,
                          },
                        ]}
                      />
                    </View>

                    <View style={{ gap: 6 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>
                        Sınıf / Durum
                      </Text>
                      <View style={styles.chipsWrap}>
                        {GRADE_LEVEL_OPTIONS.map((option) => {
                          const active = gradeLevelDraft === option;
                          return (
                            <Pressable
                              key={option}
                              onPress={() => {
                                setGradeLevelDraft(option);
                                clearAuthFieldErrors();
                              }}
                              style={[
                                styles.chip,
                                {
                                  backgroundColor: active ? colors.accent : colors.surfaceAlt,
                                  borderColor: active ? colors.accent : colors.line,
                                },
                              ]}
                            >
                              <Text
                                style={{
                                  color: active ? colors.accentInk : colors.ink,
                                  fontSize: 13,
                                  fontWeight: active ? "600" : "500",
                                }}
                              >
                                {option}
                              </Text>
                            </Pressable>
                          );
                        })}
                      </View>
                    </View>

                    <View style={{ gap: 4 }}>
                      <Text style={[styles.fieldLabel, { color: colors.muted }]}>Şehir</Text>
                      <TextInput
                        value={cityDraft}
                        onChangeText={(text) => {
                          setCityDraft(text);
                          clearAuthFieldErrors();
                        }}
                        autoCapitalize="words"
                        placeholder="Şehir"
                        placeholderTextColor={colors.muted}
                        style={[
                          styles.input,
                          {
                            backgroundColor: colors.bg,
                            borderColor: colors.lineStrong,
                            color: colors.ink,
                          },
                        ]}
                      />
                    </View>
                  </>
                ) : (
                  <View style={{ gap: 4 }}>
                    <Text style={[styles.fieldLabel, { color: colors.muted }]}>E-posta</Text>
                    <TextInput
                      value={emailDraft}
                      onChangeText={(text) => {
                        setEmailDraft(text);
                        clearAuthFieldErrors();
                      }}
                      keyboardType="email-address"
                      autoCapitalize="none"
                      autoCorrect={false}
                      placeholder="ornek@email.com"
                      placeholderTextColor={colors.muted}
                      style={[
                        styles.input,
                        {
                          backgroundColor: colors.bg,
                          borderColor: colors.lineStrong,
                          color: colors.ink,
                        },
                      ]}
                    />
                  </View>
                )}

                <View style={{ gap: 4 }}>
                  <Text style={[styles.fieldLabel, { color: colors.muted }]}>Şifre</Text>
                  <TextInput
                    value={passwordDraft}
                    onChangeText={(text) => {
                      setPasswordDraft(text);
                      clearAuthFieldErrors();
                    }}
                    secureTextEntry
                    autoCapitalize="none"
                    autoCorrect={false}
                    placeholder="••••••••"
                    placeholderTextColor={colors.muted}
                    style={[
                      styles.input,
                      {
                        backgroundColor: colors.bg,
                        borderColor: colors.lineStrong,
                        color: colors.ink,
                      },
                    ]}
                  />
                </View>
              </View>

              {visibleAuthError ? (
                <View
                  style={[
                    styles.errorBox,
                    { backgroundColor: colors.dangerBg, borderColor: colors.dangerInk },
                  ]}
                >
                  <Text style={{ color: colors.dangerInk, fontSize: 12.5, fontWeight: "600" }}>
                    {visibleAuthError}
                  </Text>
                </View>
              ) : null}

              <Pressable
                onPress={handleAuthSubmit}
                disabled={authSubmitting || authLoading}
                style={[styles.btn, { backgroundColor: colors.accent }]}
              >
                {authSubmitting || authLoading ? (
                  <ActivityIndicator color={colors.accentInk} />
                ) : (
                  <Text style={{ color: colors.accentInk, fontWeight: "600" }}>
                    {authMode === "login" ? "Giriş Yap" : "Kayıt Ol"}
                  </Text>
                )}
              </Pressable>
            </>
          )}
        </View>

        {/* Theme Mode */}
        <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <Text style={[styles.cardTitle, { color: colors.ink }]}>Görünüm Teması</Text>
          <View style={styles.themeRow}>
            {THEME_MODES.map((t) => {
              const active = mode === t.value;
              return (
                <Pressable
                  key={t.value}
                  onPress={() => setMode(t.value)}
                  style={[
                    styles.themeBtn,
                    {
                      backgroundColor: active ? colors.accent : colors.surfaceAlt,
                      borderColor: active ? colors.accent : colors.line,
                    },
                  ]}
                >
                  <Text
                    style={{
                      color: active ? colors.accentInk : colors.ink,
                      fontWeight: "600",
                      fontSize: 13.5,
                    }}
                  >
                    {t.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>

        {/* Notifications & Reminders */}
        <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <Text style={[styles.cardTitle, { color: colors.ink }]}>
            Bildirimler & Hatırlatıcılar
          </Text>

          <View style={[styles.switchRow, { borderTopColor: colors.line, marginTop: 0, paddingTop: 0, borderTopWidth: 0 }]}>
            <View style={{ flex: 1 }}>
              <Text style={{ color: colors.ink, fontWeight: "600", fontSize: 14 }}>
                Yeni İlan Bildirimleri
              </Text>
              <Text style={{ color: colors.muted, fontSize: 12.5 }}>
                Seçili filtrelere uygun yeni ilan eklendiğinde bildir
              </Text>
            </View>
            <Switch
              value={prefs.enabled && prefs.newJobAlerts}
              disabled={syncing}
              onValueChange={(val) => {
                if (val) {
                  enableNotifications();
                } else {
                  disableNotifications();
                }
              }}
              trackColor={{ true: colors.accent, false: colors.lineStrong }}
            />
          </View>

          <View style={[styles.switchRow, { borderTopColor: colors.line }]}>
            <View style={{ flex: 1 }}>
              <Text style={{ color: colors.ink, fontWeight: "600", fontSize: 14 }}>
                Son Başvuru Hatırlatıcısı (≤ 2 gün)
              </Text>
              <Text style={{ color: colors.muted, fontSize: 12.5 }}>
                Kaydedilip henüz başvurulmayan acil ilanları öne çıkar
              </Text>
            </View>
            <Switch
              value={prefs.deadlineReminders}
              onValueChange={(val) => updatePrefs({ deadlineReminders: val })}
              trackColor={{ true: colors.accent, false: colors.lineStrong }}
            />
          </View>

          <View
            style={[
              styles.filterSummaryBox,
              { backgroundColor: colors.surfaceAlt, borderColor: colors.line },
            ]}
          >
            <Text style={{ color: colors.muted, fontSize: 11.5, fontWeight: "600" }}>
              Aktif Filtre Özeti
            </Text>
            <Text style={{ color: colors.ink, fontSize: 13, fontWeight: "600" }}>
              {prefs.syncedFiltersSummary || "Henüz filtre senkronize edilmedi"}
            </Text>
            {upcomingReminders.length > 0 && (
              <Text style={{ color: colors.warnInk, fontSize: 12, fontWeight: "600" }}>
                {upcomingReminders.length} kaydedilmiş ilanın son başvurusu yaklaşıyor.
              </Text>
            )}
          </View>

          {syncing ? (
            <Text style={{ color: colors.muted, fontSize: 12.5, fontWeight: "600" }}>
              Bildirim tercihleri senkronize ediliyor...
            </Text>
          ) : syncError ? (
            <Text style={{ color: colors.dangerInk, fontSize: 12.5, fontWeight: "600" }}>
              {syncError}
            </Text>
          ) : (
            <Text
              style={{
                color: prefs.enabled ? colors.successInk : colors.muted,
                fontSize: 12.5,
                fontWeight: "600",
              }}
            >
              {prefs.enabled
                ? "Yeni ilan bildirimleri aktif."
                : "Yeni ilan bildirimleri şu an kapalı."}
            </Text>
          )}
        </View>

        {/* API Connection */}
        <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <Text style={[styles.cardTitle, { color: colors.ink }]}>Backend API Bağlantısı</Text>
          <Text style={{ color: colors.muted, fontSize: 13, lineHeight: 19 }}>
            Aynı Wi-Fi ağındaki cihazdan bağlanmak için API&apos;yi{" "}
            <Text style={{ fontWeight: "700", color: colors.ink }}>
              python3 main.py --api --host 0.0.0.0
            </Text>{" "}
            ile başlatıp bilgisayarınızın yerel IP adresini yazın (ör. http://192.168.1.25:8000).
          </Text>

          <TextInput
            value={urlDraft}
            onChangeText={setUrlDraft}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            placeholder="http://127.0.0.1:8000"
            placeholderTextColor={colors.muted}
            style={[
              styles.input,
              {
                backgroundColor: colors.bg,
                borderColor: colors.lineStrong,
                color: colors.ink,
              },
            ]}
          />

          <View style={styles.btnRow}>
            <Pressable
              onPress={resetApiUrl}
              style={[styles.btn, { borderColor: colors.lineStrong, borderWidth: 1 }]}
            >
              <Text style={{ color: colors.ink, fontWeight: "600" }}>Varsayılan</Text>
            </Pressable>
            <Pressable
              onPress={handleTestAndSave}
              disabled={testing}
              style={[styles.btn, { backgroundColor: colors.accent, flex: 1.5 }]}
            >
              {testing ? (
                <ActivityIndicator color={colors.accentInk} />
              ) : (
                <Text style={{ color: colors.accentInk, fontWeight: "600" }}>Test et ve kaydet</Text>
              )}
            </Pressable>
          </View>

          {testResult && (
            <Text
              style={{
                color: testResult.ok ? colors.successInk : colors.dangerInk,
                fontSize: 13,
                fontWeight: "600",
              }}
            >
              {testResult.text}
            </Text>
          )}

          <View style={[styles.switchRow, { borderTopColor: colors.line }]}>
            <View style={{ flex: 1 }}>
              <Text style={{ color: colors.ink, fontWeight: "600", fontSize: 14 }}>
                Önizleme Modu
              </Text>
              <Text style={{ color: colors.muted, fontSize: 12.5 }}>
                Sunucu kapalıyken örnek verilerle incele
              </Text>
            </View>
            <Switch
              value={previewMode}
              onValueChange={setPreviewMode}
              trackColor={{ true: colors.accent, false: colors.lineStrong }}
            />
          </View>
        </View>

        {/* Department Breakdown */}
        {categories.length > 0 && (
          <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }]}>
            <Text style={[styles.cardTitle, { color: colors.ink }]}>Bölüm Yoğunluğu</Text>
            <View style={{ gap: 10 }}>
              {categories.map((cat) => (
                <View key={cat.name} style={{ gap: 4 }}>
                  <View style={styles.catRow}>
                    <Text style={{ color: colors.ink, fontSize: 13, flex: 1 }} numberOfLines={1}>
                      {cat.name}
                    </Text>
                    <Text style={{ color: colors.muted, fontSize: 12.5, fontWeight: "600" }}>
                      {cat.count}
                    </Text>
                  </View>
                  <View style={[styles.barTrack, { backgroundColor: colors.surfaceAlt }]}>
                    <View
                      style={[
                        styles.barFill,
                        {
                          backgroundColor: colors.accent,
                          width: `${Math.max(8, Math.round((cat.count / maxCat) * 100))}%`,
                        },
                      ]}
                    />
                  </View>
                </View>
              ))}
            </View>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  content: {
    padding: SPACING.lg,
    gap: 16,
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
  },
  title: {
    fontSize: 20,
    fontWeight: "700",
  },
  sub: {
    fontSize: 13,
  },
  statsGrid: {
    flexDirection: "row",
    gap: 12,
  },
  statCard: {
    flex: 1,
    padding: SPACING.lg,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    gap: 4,
  },
  statLabel: {
    fontSize: 12.5,
    fontWeight: "600",
  },
  statValue: {
    fontSize: 26,
    fontWeight: "700",
  },
  card: {
    padding: SPACING.lg,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    gap: 12,
  },
  cardTitle: {
    fontSize: 16,
    fontWeight: "700",
  },
  themeRow: {
    flexDirection: "row",
    gap: 8,
  },
  themeBtn: {
    flex: 1,
    height: 40,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  input: {
    height: 44,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    paddingHorizontal: 12,
    fontSize: 13.5,
  },
  btnRow: {
    flexDirection: "row",
    gap: 10,
  },
  btn: {
    flex: 1,
    height: 42,
    borderRadius: RADIUS.sm,
    alignItems: "center",
    justifyContent: "center",
  },
  switchRow: {
    marginTop: 4,
    paddingTop: 12,
    borderTopWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
  },
  catRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  barTrack: {
    height: 6,
    borderRadius: 999,
    overflow: "hidden",
  },
  barFill: {
    height: "100%",
    borderRadius: 999,
  },
  filterSummaryBox: {
    padding: 10,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    gap: 4,
  },
  fieldLabel: {
    fontSize: 12,
    fontWeight: "600",
  },
  fieldHint: {
    fontSize: 11.5,
  },
  chipsWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: RADIUS.pill,
    borderWidth: 1,
  },
  syncStatusRow: {
    marginTop: 2,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  syncDot: {
    width: 8,
    height: 8,
    borderRadius: 999,
  },
  errorBox: {
    padding: 10,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
  },
});
