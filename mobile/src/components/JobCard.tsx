import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { CompanyLogo } from "@/components/CompanyLogo";
import { getJobPlatforms } from "@/services/url";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";
import { ApplicationStatus, JobSummary } from "@/types/job";

interface JobCardProps {
  job: JobSummary;
  selectedDepartment?: string;
  savedStatus?: ApplicationStatus;
  isApplied?: boolean;
  onPress: () => void;
  onToggleSave: () => void;
  onToggleApplied?: () => void;
}

function daysRemaining(deadline: string | null): number | null {
  if (!deadline || deadline === "Bilinmiyor") return null;
  const match = deadline.match(/^(\d{2})\.(\d{2})\.(\d{4})$/);
  if (!match) return null;
  const target = new Date(Number(match[3]), Number(match[2]) - 1, Number(match[1]));
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.ceil((target.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
}

const STATUS_LABELS: Record<ApplicationStatus, string> = {
  saved: "Kaydedildi",
  applied: "Başvuruldu",
  interview: "Mülakat",
};

export function JobCard({
  job,
  selectedDepartment,
  savedStatus,
  isApplied = false,
  onPress,
  onToggleSave,
  onToggleApplied,
}: JobCardProps) {
  const { colors } = useTheme();
  const platforms = getJobPlatforms(job);
  const facts = [job.location, job.work_model, job.job_type].filter(
    (v) => Boolean(v) && v !== "Bilinmiyor"
  );
  const remaining = job.is_active ? daysRemaining(job.application_deadline) : null;
  const isUrgent = remaining !== null && remaining >= 0 && remaining <= 3;
  const effectiveStatus = savedStatus ?? (isApplied ? "applied" : undefined);
  const departmentLabel = job.department_category
    ? selectedDepartment && job.department_category !== selectedDepartment
      ? job.department_category === "Genel / Çok Disiplinli"
        ? `${selectedDepartment} · Çok Disiplinli`
        : `${job.department_category} (+${selectedDepartment})`
      : job.department_category
    : null;

  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [
        styles.card,
        {
          backgroundColor: colors.surface,
          borderColor: colors.line,
          opacity: pressed ? 0.94 : job.is_active ? 1 : 0.85,
        },
      ]}
    >
      <View style={styles.header}>
        <View style={styles.brandRow}>
          <CompanyLogo logoUrl={job.company_logo_url} companyName={job.company_name} />
          <View style={styles.titleCol}>
            <Text style={[styles.company, { color: colors.muted }]} numberOfLines={1}>
              {job.company_name}
            </Text>
            <Text style={[styles.title, { color: colors.ink }]} numberOfLines={2}>
              {job.title}
            </Text>
          </View>
        </View>

        <View style={styles.actionStack}>
          <Pressable
            onPress={onToggleSave}
            hitSlop={8}
            accessibilityLabel={savedStatus ? "Kaydı kaldır" : "İlanı kaydet"}
            style={[
              styles.bookmarkBtn,
              {
                backgroundColor: savedStatus ? colors.accentSoft : colors.surfaceAlt,
                borderColor: savedStatus ? colors.accent : colors.line,
              },
            ]}
          >
            <Ionicons
              name={savedStatus ? "bookmark" : "bookmark-outline"}
              size={16}
              color={savedStatus ? colors.accent : colors.muted}
            />
          </Pressable>

          {onToggleApplied && (
            <Pressable
              onPress={onToggleApplied}
              hitSlop={8}
              accessibilityLabel={
                isApplied ? "Başvurulanlardan çıkar" : "Başvuruldu olarak işaretle"
              }
              style={[
                styles.bookmarkBtn,
                {
                  backgroundColor: isApplied ? colors.successBg : colors.surfaceAlt,
                  borderColor: isApplied ? colors.successInk : colors.line,
                },
              ]}
            >
              <Ionicons
                name={isApplied ? "checkmark-circle" : "checkmark-circle-outline"}
                size={16}
                color={isApplied ? colors.successInk : colors.muted}
              />
            </Pressable>
          )}
        </View>
      </View>

      <View style={styles.badges}>
        {!job.is_active && (
          <View style={[styles.badge, { backgroundColor: colors.dangerBg }]}>
            <Text style={[styles.badgeText, { color: colors.dangerInk }]}>Süresi Doldu</Text>
          </View>
        )}
        {departmentLabel && (
          <View style={[styles.badge, { backgroundColor: colors.accentSoft }]}>
            <Text style={[styles.badgeText, { color: colors.accent }]}>{departmentLabel}</Text>
          </View>
        )}
        {effectiveStatus && (
          <View style={[styles.badge, { backgroundColor: colors.successBg }]}>
            <Text style={[styles.badgeText, { color: colors.successInk }]}>
              {STATUS_LABELS[effectiveStatus]}
            </Text>
          </View>
        )}
      </View>

      {facts.length > 0 && (
        <Text style={[styles.facts, { color: colors.muted }]} numberOfLines={1}>
          {facts.join(" · ")}
        </Text>
      )}

      <Text style={[styles.summary, { color: colors.muted }]} numberOfLines={2}>
        {job.short_summary && job.short_summary !== "Bilinmiyor"
          ? job.short_summary
          : "Detayları görmek ve başvurmak için dokunun."}
      </Text>

      {platforms.length > 0 && (
        <View style={styles.sourceRow}>
          <Ionicons name="globe-outline" size={12} color={colors.muted} />
          <Text style={[styles.sourceRowText, { color: colors.muted }]} numberOfLines={1}>
            Kaynak: <Text style={{ color: colors.ink, fontWeight: "600" }}>{platforms.join(" + ")}</Text>
          </Text>
        </View>
      )}

      <View style={[styles.footer, { borderTopColor: colors.line }]}>
        <Text
          style={[
            styles.deadline,
            {
              color: isUrgent ? colors.dangerInk : colors.muted,
              fontWeight: isUrgent ? "700" : "500",
            },
          ]}
          numberOfLines={1}
        >
          Son: {job.application_deadline || "Bilinmiyor"}
        </Text>
        <View style={styles.detailHint}>
          <Text style={[styles.detailHintText, { color: colors.accent }]}>Detaylar</Text>
          <Ionicons name="chevron-forward" size={14} color={colors.accent} />
        </View>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    padding: SPACING.lg,
    gap: SPACING.md,
  },
  header: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: SPACING.md,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: SPACING.md,
    flex: 1,
  },
  titleCol: {
    flex: 1,
  },
  company: {
    fontSize: 12.5,
    fontWeight: "600",
  },
  sourceRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
  },
  sourceRowText: {
    fontSize: 11.5,
    fontWeight: "500",
  },
  title: {
    marginTop: 2,
    fontSize: 16,
    fontWeight: "700",
    lineHeight: 21,
  },
  actionStack: {
    flexDirection: "column",
    gap: 6,
    alignItems: "center",
  },
  bookmarkBtn: {
    width: 34,
    height: 34,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  badges: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  badge: {
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  badgeText: {
    fontSize: 11.5,
    fontWeight: "600",
  },
  facts: {
    fontSize: 12.5,
    fontWeight: "500",
  },
  summary: {
    fontSize: 13.5,
    lineHeight: 19,
  },
  footer: {
    paddingTop: SPACING.md,
    borderTopWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  deadline: {
    fontSize: 12,
    fontWeight: "500",
  },
  detailHint: {
    flexDirection: "row",
    alignItems: "center",
    gap: 3,
  },
  detailHintText: {
    fontSize: 13,
    fontWeight: "600",
  },
});
