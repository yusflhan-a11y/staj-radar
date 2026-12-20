import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { CompanyLogo } from "@/components/CompanyLogo";
import { EmptyState } from "@/components/EmptyState";
import { useAppConfig } from "@/context/AppConfigContext";
import { useBookmarks } from "@/context/BookmarksContext";
import { fetchJobDetail } from "@/services/api";
import { SAMPLE_JOBS } from "@/services/sampleData";
import { getJobPlatforms, isSafeHttpUrl } from "@/services/url";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";
import { ApplicationStatus, JobDetail } from "@/types/job";

const STATUS_ITEMS: { value: ApplicationStatus; label: string }[] = [
  { value: "saved", label: "Kaydedildi" },
  { value: "applied", label: "Başvuruldu" },
  { value: "interview", label: "Mülakat" },
];

export default function JobDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { colors } = useTheme();
  const { apiUrl, previewMode } = useAppConfig();
  const {
    savedMap,
    appliedMap,
    notesMap,
    hiddenMap,
    toggleSave,
    toggleApplied,
    setStatus,
    setJobNote,
    hideJob,
    unhideJob,
  } = useBookmarks();

  const [job, setJob] = useState<JobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const savedMapRef = useRef(savedMap);
  savedMapRef.current = savedMap;
  const appliedMapRef = useRef(appliedMap);
  appliedMapRef.current = appliedMap;

  useEffect(() => {
    const jobId = Number(id);
    if (!Number.isFinite(jobId)) {
      setError("Geçersiz ilan numarası.");
      setLoading(false);
      return;
    }

    if (previewMode) {
      const found = SAMPLE_JOBS.find((j) => j.id === jobId) || null;
      if (!found) setError("Örnek ilan bulunamadı.");
      setJob(found);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    fetchJobDetail(apiUrl, jobId)
      .then((res) => setJob(res))
      .catch((err) => {
        const cached = savedMapRef.current[jobId]?.job ?? appliedMapRef.current[jobId]?.job;
        if (cached) {
          setJob({
            ...cached,
            full_description: cached.short_summary ?? null,
            source_department: null,
          });
          return;
        }
        setError(err instanceof Error ? err.message : "İlan detayı yüklenemedi.");
      })
      .finally(() => setLoading(false));
  }, [id, apiUrl, previewMode]);

  if (loading) {
    return (
      <View style={[styles.center, { backgroundColor: colors.bg }]}>
        <ActivityIndicator size="large" color={colors.accent} />
        <Text style={{ color: colors.muted, marginTop: 10 }}>İlan detayları yükleniyor...</Text>
      </View>
    );
  }

  if (error || !job) {
    return (
      <View style={[styles.center, { backgroundColor: colors.bg, padding: 20 }]}>
        <EmptyState
          icon="alert-circle-outline"
          title="İlan yüklenemedi"
          description={error || "İlan bulunamadı."}
        />
      </View>
    );
  }

  const savedEntry = savedMap[job.id];
  const appliedEntry = appliedMap[job.id];
  const activeStatus = savedEntry?.status ?? appliedEntry?.status;
  const noteText = notesMap[job.id] ?? "";
  const isHidden = Boolean(hiddenMap[job.id]);
  const platforms = getJobPlatforms(job);
  const validAltSources = (job.alternate_sources ?? []).filter(
    (alt) => alt.platform && isSafeHttpUrl(alt.url)
  );
  const canOpenPrimary = isSafeHttpUrl(job.job_url);

  const openSafeUrl = (url: string) => {
    if (isSafeHttpUrl(url)) {
      Linking.openURL(url).catch(() => {});
    }
  };

  const handleShare = () => {
    const lines = [`${job.title} — ${job.company_name}`];
    const details: string[] = [];
    if (job.location && job.location !== "Bilinmiyor") {
      details.push(`Konum: ${job.location}`);
    }
    if (job.application_deadline && job.application_deadline !== "Bilinmiyor") {
      details.push(`Son Başvuru: ${job.application_deadline}`);
    }
    if (details.length > 0) {
      lines.push(details.join(" · "));
    }
    if (canOpenPrimary) {
      lines.push(job.job_url);
    }
    Share.share({
      message: lines.join("\n"),
    }).catch(() => {});
  };

  const handleToggleHide = () => {
    if (isHidden) {
      unhideJob(job.id);
      return;
    }
    hideJob(job.id);
    if (router.canGoBack()) {
      router.back();
    }
  };

  const handleApply = () => {
    if (canOpenPrimary) {
      openSafeUrl(job.job_url);
    }
  };

  const metaItems = [
    { label: "Kaynak Platform", value: platforms.join(" + ") || "Bilinmiyor" },
    { label: "Bölüm Kategorisi", value: job.department_category || "Bilinmiyor" },
    { label: "Kaynak Departman", value: job.source_department || "Bilinmiyor" },
    { label: "Şehir / Lokasyon", value: job.location || "Bilinmiyor" },
    { label: "Çalışma Şekli", value: job.work_model || "Bilinmiyor" },
    { label: "İlan Türü", value: job.job_type || "Bilinmiyor" },
    { label: "Son Başvuru", value: job.application_deadline || "Bilinmiyor" },
    { label: "Yayınlanma", value: job.published_at || "Bilinmiyor" },
    { label: "Durum", value: job.is_active ? "Aktif (Açık)" : "Süresi Doldu" },
  ];

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: colors.bg }]} edges={["bottom"]}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.heroHeader}>
          <CompanyLogo logoUrl={job.company_logo_url} companyName={job.company_name} size={52} />
          <View style={{ flex: 1 }}>
            <Text style={{ color: colors.muted, fontSize: 13.5, fontWeight: "600" }}>
              {job.company_name}
            </Text>
            <Text style={[styles.title, { color: colors.ink }]}>{job.title}</Text>
          </View>
          <Pressable
            onPress={handleShare}
            style={[styles.shareBtn, { backgroundColor: colors.surface, borderColor: colors.line }]}
            accessibilityLabel="İlanı paylaş"
          >
            <Ionicons name="share-outline" size={18} color={colors.ink} />
          </Pressable>
        </View>

        {/* Application Status */}
        <View style={[styles.box, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <View style={styles.boxHeaderRow}>
            <Text style={[styles.boxTitle, { color: colors.muted }]}>Başvuru Takibi</Text>
            <Pressable
              onPress={handleToggleHide}
              accessibilityLabel={isHidden ? "Gizlemeyi kaldır" : "İlanı gizle"}
              style={[
                styles.hideInlineBtn,
                {
                  backgroundColor: isHidden ? colors.dangerBg : colors.surfaceAlt,
                  borderColor: isHidden ? colors.dangerInk : colors.line,
                },
              ]}
            >
              <Ionicons
                name="eye-off-outline"
                size={14}
                color={isHidden ? colors.dangerInk : colors.muted}
              />
              <Text
                style={{
                  color: isHidden ? colors.dangerInk : colors.muted,
                  fontSize: 12,
                  fontWeight: "600",
                }}
              >
                {isHidden ? "Gizlendi (Geri getir)" : "İlgilenmiyorum / Gizle"}
              </Text>
            </Pressable>
          </View>
          <View style={styles.statusRow}>
            {STATUS_ITEMS.map((item) => {
              const active = activeStatus === item.value;
              return (
                <Pressable
                  key={item.value}
                  onPress={() => setStatus(job, item.value)}
                  style={[
                    styles.statusPill,
                    {
                      backgroundColor: active ? colors.accent : colors.surfaceAlt,
                      borderColor: active ? colors.accent : colors.line,
                    },
                  ]}
                >
                  <Text
                    style={{
                      color: active ? colors.accentInk : colors.ink,
                      fontSize: 12.5,
                      fontWeight: "600",
                    }}
                  >
                    {item.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>

        {/* Personal Local Notes */}
        <View style={[styles.box, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <View style={styles.boxHeaderRow}>
            <Text style={[styles.boxTitle, { color: colors.muted }]}>Kişisel Notum</Text>
            {noteText.trim().length > 0 && (
              <Pressable onPress={() => setJobNote(job.id, "")} hitSlop={8}>
                <Text style={{ color: colors.accent, fontSize: 12, fontWeight: "600" }}>
                  Notu temizle
                </Text>
              </Pressable>
            )}
          </View>
          <TextInput
            value={noteText}
            onChangeText={(text) => setJobNote(job.id, text)}
            placeholder="Mülakat tarihi, referans veya hazırlık notlarını buraya ekle..."
            placeholderTextColor={colors.muted}
            multiline
            textAlignVertical="top"
            style={[
              styles.noteInput,
              {
                backgroundColor: colors.surfaceAlt,
                borderColor: colors.lineStrong,
                color: colors.ink,
              },
            ]}
          />
          <Text style={{ color: colors.muted, fontSize: 11.5 }}>
            Yalnızca bu cihazda saklanır
          </Text>
        </View>

        {/* Metadata Grid */}
        <View style={styles.metaGrid}>
          {metaItems.map((m) => (
            <View
              key={m.label}
              style={[styles.metaCell, { backgroundColor: colors.surface, borderColor: colors.line }]}
            >
              <Text style={{ color: colors.muted, fontSize: 11.5 }}>{m.label}</Text>
              <Text style={{ color: colors.ink, fontSize: 13.5, fontWeight: "600", marginTop: 3 }}>
                {m.value}
              </Text>
            </View>
          ))}
        </View>

        {/* Alternate Sources */}
        {validAltSources.length > 0 && (
          <View style={[styles.box, { backgroundColor: colors.surface, borderColor: colors.line }]}>
            <Text style={[styles.boxTitle, { color: colors.muted }]}>Alternatif Kaynaklar</Text>
            <View style={{ gap: 8 }}>
              {validAltSources.map((alt) => (
                <Pressable
                  key={`${alt.platform}:${alt.url}`}
                  onPress={() => openSafeUrl(alt.url)}
                  style={[
                    styles.altSourceBtn,
                    { backgroundColor: colors.surfaceAlt, borderColor: colors.line },
                  ]}
                >
                  <Text style={{ color: colors.ink, fontSize: 13.5, fontWeight: "600", flex: 1 }}>
                    {alt.platform} üzerinde aç
                  </Text>
                  <Ionicons name="open-outline" size={16} color={colors.accent} />
                </Pressable>
              ))}
            </View>
          </View>
        )}

        {/* Full Description */}
        <View style={[styles.box, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <Text style={[styles.boxTitle, { color: colors.ink }]}>İlan Açıklaması</Text>
          <Text style={[styles.descText, { color: colors.ink }]}>
            {job.full_description && job.full_description !== "Bilinmiyor"
              ? job.full_description
              : job.short_summary || "İlan açıklaması bulunamadı."}
          </Text>
        </View>
      </ScrollView>

      <View
        style={[
          styles.bottomBar,
          { backgroundColor: colors.surface, borderTopColor: colors.line },
        ]}
      >
        <Pressable
          onPress={() => toggleSave(job)}
          accessibilityLabel={savedEntry ? "Kaydı kaldır" : "İlanı kaydet"}
          style={[
            styles.saveBtn,
            {
              backgroundColor: savedEntry ? colors.accentSoft : colors.surfaceAlt,
              borderColor: savedEntry ? colors.accent : colors.line,
            },
          ]}
        >
          <Ionicons
            name={savedEntry ? "bookmark" : "bookmark-outline"}
            size={18}
            color={savedEntry ? colors.accent : colors.ink}
          />
          <Text style={{ color: savedEntry ? colors.accent : colors.ink, fontWeight: "600" }}>
            {savedEntry ? "Kayıtlı" : "Kaydet"}
          </Text>
        </Pressable>

        <Pressable
          onPress={() => toggleApplied(job)}
          accessibilityLabel={
            appliedEntry ? "Başvurulanlardan çıkar" : "Başvuruldu olarak işaretle"
          }
          style={[
            styles.appliedBtn,
            {
              backgroundColor: appliedEntry ? colors.successBg : colors.surfaceAlt,
              borderColor: appliedEntry ? colors.successInk : colors.line,
            },
          ]}
        >
          <Ionicons
            name={appliedEntry ? "checkmark-circle" : "checkmark-circle-outline"}
            size={20}
            color={appliedEntry ? colors.successInk : colors.ink}
          />
        </Pressable>

        <Pressable
          onPress={handleApply}
          disabled={!canOpenPrimary}
          style={[
            styles.applyBtn,
            { backgroundColor: canOpenPrimary ? colors.accent : colors.lineStrong },
          ]}
        >
          <Text style={{ color: colors.accentInk, fontWeight: "700", fontSize: 15 }}>
            {job.source_platform ? `${job.source_platform} Üzerinden Başvur` : "Orijinal İlanda Başvur"}
          </Text>
          <Ionicons name="open-outline" size={16} color={colors.accentInk} />
        </Pressable>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  scroll: {
    padding: SPACING.lg,
    gap: 14,
  },
  heroHeader: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 12,
  },
  title: {
    marginTop: 2,
    fontSize: 19,
    fontWeight: "700",
    lineHeight: 25,
  },
  shareBtn: {
    width: 38,
    height: 38,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  box: {
    padding: SPACING.lg,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    gap: 10,
  },
  boxTitle: {
    fontSize: 13,
    fontWeight: "700",
    textTransform: "uppercase",
    letterSpacing: 0.4,
  },
  boxHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
    flexWrap: "wrap",
  },
  hideInlineBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.pill,
    borderWidth: 1,
  },
  noteInput: {
    minHeight: 84,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    lineHeight: 20,
  },
  statusRow: {
    flexDirection: "row",
    gap: 8,
  },
  statusPill: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    alignItems: "center",
  },
  metaGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  metaCell: {
    width: "48%",
    padding: 12,
    borderRadius: RADIUS.md,
    borderWidth: 1,
  },
  descText: {
    fontSize: 14.5,
    lineHeight: 22,
  },
  altSourceBtn: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    gap: 8,
  },
  bottomBar: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 10,
  },
  saveBtn: {
    height: 48,
    paddingHorizontal: 14,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  appliedBtn: {
    width: 48,
    height: 48,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  applyBtn: {
    flex: 1,
    height: 48,
    borderRadius: RADIUS.md,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
});
