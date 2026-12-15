import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import React from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { useNotifications } from "@/context/NotificationsContext";
import { buildFiltersSummary } from "@/services/notifications";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";
import type { FilterState } from "@/types/job";

interface NotificationPromptCardProps {
  filters: FilterState;
}

export function NotificationPromptCard({ filters }: NotificationPromptCardProps) {
  const { colors } = useTheme();
  const {
    prefs,
    upcomingReminders,
    syncing,
    enableNotifications,
    dismissPrompt,
  } = useNotifications();

  const showOptIn = !prefs.enabled && !prefs.promptDismissed;
  const showReminders = prefs.deadlineReminders && upcomingReminders.length > 0;

  if (!showOptIn && !showReminders) {
    return null;
  }

  const filterSummary = buildFiltersSummary(filters);

  return (
    <View style={styles.stack}>
      {showOptIn && (
        <View
          style={[
            styles.card,
            {
              backgroundColor: colors.surface,
              borderColor: colors.lineStrong,
            },
          ]}
        >
          <View style={styles.rowHeader}>
            <View style={[styles.iconBadge, { backgroundColor: colors.accentSoft }]}>
              <Ionicons name="notifications-outline" size={18} color={colors.accent} />
            </View>
            <View style={styles.textCol}>
              <Text style={[styles.optInTitle, { color: colors.ink }]}>
                Seçili filtrelerinle eşleşen yeni ilan düşünce telefonuna bildirim gelsin mi?
              </Text>
              <Text style={[styles.filterSub, { color: colors.muted }]} numberOfLines={2}>
                Filtre: {filterSummary}
              </Text>
            </View>
          </View>

          <View style={styles.btnRow}>
            <Pressable
              onPress={dismissPrompt}
              disabled={syncing}
              style={({ pressed }) => [
                styles.secondaryBtn,
                {
                  borderColor: colors.lineStrong,
                  opacity: pressed ? 0.75 : 1,
                },
              ]}
            >
              <Text style={[styles.secondaryBtnText, { color: colors.muted }]}>
                Şimdi Değil
              </Text>
            </Pressable>

            <Pressable
              onPress={() => enableNotifications(filters)}
              disabled={syncing}
              style={({ pressed }) => [
                styles.primaryBtn,
                {
                  backgroundColor: colors.accent,
                  opacity: pressed ? 0.85 : 1,
                },
              ]}
            >
              {syncing ? (
                <ActivityIndicator size="small" color={colors.accentInk} />
              ) : (
                <>
                  <Ionicons name="notifications" size={15} color={colors.accentInk} />
                  <Text style={[styles.primaryBtnText, { color: colors.accentInk }]}>
                    Bildirimleri Aç
                  </Text>
                </>
              )}
            </Pressable>
          </View>
        </View>
      )}

      {showReminders && (
        <View
          style={[
            styles.card,
            {
              backgroundColor: colors.warnBg,
              borderColor: colors.warnInk,
            },
          ]}
        >
          <View style={styles.reminderHeader}>
            <View style={styles.reminderTitleWrap}>
              <Ionicons name="alarm-outline" size={18} color={colors.warnInk} />
              <Text style={[styles.reminderTitle, { color: colors.warnInk }]}>
                Son Başvuru Hatırlatıcısı
              </Text>
            </View>
            <View style={[styles.countPill, { backgroundColor: colors.surface }]}>
              <Text style={[styles.countText, { color: colors.warnInk }]}>
                {upcomingReminders.length} ilan
              </Text>
            </View>
          </View>

          <View style={styles.reminderList}>
            {upcomingReminders.map((item) => {
              const isToday = item.daysLeft === 0;
              return (
                <Pressable
                  key={item.job.id}
                  onPress={() => router.push(`/job/${item.job.id}`)}
                  style={({ pressed }) => [
                    styles.reminderItem,
                    {
                      backgroundColor: colors.surface,
                      borderColor: colors.line,
                      opacity: pressed ? 0.85 : 1,
                    },
                  ]}
                >
                  <View style={styles.reminderItemText}>
                    <Text style={[styles.companyText, { color: colors.muted }]} numberOfLines={1}>
                      {item.job.company_name}
                    </Text>
                    <Text style={[styles.jobTitleText, { color: colors.ink }]} numberOfLines={1}>
                      {item.job.title}
                    </Text>
                  </View>

                  <View
                    style={[
                      styles.urgencyBadge,
                      {
                        backgroundColor: isToday ? colors.dangerBg : colors.warnBg,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.urgencyText,
                        { color: isToday ? colors.dangerInk : colors.warnInk },
                      ]}
                    >
                      {item.urgencyLabel}
                    </Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  stack: {
    gap: 10,
    marginBottom: 12,
  },
  card: {
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    padding: SPACING.md,
    gap: 12,
  },
  rowHeader: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
  },
  iconBadge: {
    width: 36,
    height: 36,
    borderRadius: RADIUS.sm,
    alignItems: "center",
    justifyContent: "center",
  },
  textCol: {
    flex: 1,
    gap: 3,
  },
  optInTitle: {
    fontSize: 13.5,
    fontWeight: "700",
    lineHeight: 19,
  },
  filterSub: {
    fontSize: 12,
    lineHeight: 17,
  },
  btnRow: {
    flexDirection: "row",
    gap: 8,
  },
  secondaryBtn: {
    flex: 1,
    height: 38,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 10,
  },
  secondaryBtnText: {
    fontSize: 13,
    fontWeight: "600",
  },
  primaryBtn: {
    flex: 1.35,
    height: 38,
    borderRadius: RADIUS.sm,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingHorizontal: 12,
  },
  primaryBtnText: {
    fontSize: 13,
    fontWeight: "700",
  },
  reminderHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  reminderTitleWrap: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  reminderTitle: {
    fontSize: 14,
    fontWeight: "700",
  },
  countPill: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  countText: {
    fontSize: 11.5,
    fontWeight: "700",
  },
  reminderList: {
    gap: 8,
  },
  reminderItem: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
    paddingHorizontal: 10,
    paddingVertical: 9,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
  },
  reminderItemText: {
    flex: 1,
    gap: 2,
  },
  companyText: {
    fontSize: 11.5,
    fontWeight: "600",
  },
  jobTitleText: {
    fontSize: 13,
    fontWeight: "700",
  },
  urgencyBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  urgencyText: {
    fontSize: 11.5,
    fontWeight: "700",
  },
});
