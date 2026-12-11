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
  savedStatus?: ApplicationStatus;
  onPress: () => void;
  onToggleSave: () => void;
}

const STATUS_LABELS: Record<ApplicationStatus, string> = {
  saved: "Kaydedildi",
  applied: "Başvuruldu",
  interview: "Mülakat",
};

export function JobCard({ job, savedStatus, onPress, onToggleSave }: JobCardProps) {
  const { colors } = useTheme();
  const platforms = getJobPlatforms(job);
  const facts = [job.location, job.work_model, job.job_type].filter(
    (v) => Boolean(v) && v !== "Bilinmiyor"
  );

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

        <Pressable
          onPress={onToggleSave}
          hitSlop={10}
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
            size={17}
            color={savedStatus ? colors.accent : colors.muted}
          />
        </Pressable>
      </View>

      <View style={styles.badges}>
        {!job.is_active && (
          <View style={[styles.badge, { backgroundColor: colors.dangerBg }]}>
            <Text style={[styles.badgeText, { color: colors.dangerInk }]}>Süresi Doldu</Text>
          </View>
        )}
        {platforms.length > 0 && (
          <View style={[styles.badge, { backgroundColor: colors.surfaceAlt }]}>
            <Text style={[styles.badgeText, { color: colors.ink }]}>
              {platforms.join(" + ")}
            </Text>
          </View>
        )}
        {job.department_category && (
          <View style={[styles.badge, { backgroundColor: colors.accentSoft }]}>
            <Text style={[styles.badgeText, { color: colors.accent }]}>
              {job.department_category}
            </Text>
          </View>
        )}
        {savedStatus && (
          <View style={[styles.badge, { backgroundColor: colors.successBg }]}>
            <Text style={[styles.badgeText, { color: colors.successInk }]}>
              {STATUS_LABELS[savedStatus]}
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

      <View style={[styles.footer, { borderTopColor: colors.line }]}>
        <Text style={[styles.deadline, { color: colors.muted }]}>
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
  title: {
    marginTop: 2,
    fontSize: 16,
    fontWeight: "700",
    lineHeight: 21,
  },
  bookmarkBtn: {
    width: 36,
    height: 36,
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
