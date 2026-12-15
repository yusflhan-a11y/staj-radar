import { router, useFocusEffect } from "expo-router";
import React, { useCallback, useMemo, useState } from "react";
import { FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { EmptyState } from "@/components/EmptyState";
import { JobCard } from "@/components/JobCard";
import { useAppConfig } from "@/context/AppConfigContext";
import { useBookmarks } from "@/context/BookmarksContext";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";
import { ApplicationStatus } from "@/types/job";

const STATUS_FILTERS: { key: "all" | ApplicationStatus; label: string }[] = [
  { key: "all", label: "Tümü" },
  { key: "saved", label: "Kaydedildi" },
  { key: "applied", label: "Başvuruldu" },
  { key: "interview", label: "Mülakat" },
];

export default function SavedScreen() {
  const { colors } = useTheme();
  const { apiUrl, previewMode } = useAppConfig();
  const {
    savedList,
    appliedMap,
    toggleSave,
    toggleApplied,
    setStatus,
    refreshSavedJobs,
  } = useBookmarks();
  const [filter, setFilter] = useState<"all" | ApplicationStatus>("all");

  useFocusEffect(
    useCallback(() => {
      if (!previewMode) {
        refreshSavedJobs(apiUrl).catch(() => {});
      }
    }, [apiUrl, previewMode, refreshSavedJobs])
  );

  const filtered = useMemo(() => {
    if (filter === "all") return savedList;
    return savedList.filter((entry) => entry.status === filter);
  }, [savedList, filter]);

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: colors.bg }]} edges={["top"]}>
      <View style={[styles.header, { borderBottomColor: colors.line }]}>
        <Text style={[styles.title, { color: colors.ink }]}>Kaydedilen İlanlar</Text>
        <Text style={[styles.sub, { color: colors.muted }]}>
          Başvuru durumunu takip ettiğin {savedList.length} ilan
        </Text>
      </View>

      <View style={styles.filterRow}>
        {STATUS_FILTERS.map((item) => {
          const active = filter === item.key;
          return (
            <Pressable
              key={item.key}
              onPress={() => setFilter(item.key)}
              style={[
                styles.filterPill,
                {
                  backgroundColor: active ? colors.accent : colors.surface,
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

      <FlatList
        data={filtered}
        keyExtractor={(entry) => String(entry.job.id)}
        contentContainerStyle={styles.list}
        ItemSeparatorComponent={() => <View style={{ height: 12 }} />}
        renderItem={({ item }) => (
          <View style={{ gap: 8 }}>
            <JobCard
              job={item.job}
              savedStatus={item.status}
              isApplied={Boolean(appliedMap[item.job.id])}
              onToggleSave={() => toggleSave(item.job)}
              onToggleApplied={() => toggleApplied(item.job)}
              onPress={() =>
                router.push({
                  pathname: "/job/[id]",
                  params: { id: String(item.job.id) },
                })
              }
            />
            <View style={styles.quickStatusRow}>
              {(["saved", "applied", "interview"] as const).map((st) => {
                const selected = item.status === st;
                const label =
                  st === "saved" ? "Kaydedildi" : st === "applied" ? "Başvuruldu" : "Mülakat";
                return (
                  <Pressable
                    key={st}
                    onPress={() => setStatus(item.job, st)}
                    style={[
                      styles.statusChip,
                      {
                        backgroundColor: selected ? colors.accentSoft : colors.surface,
                        borderColor: selected ? colors.accent : colors.line,
                      },
                    ]}
                  >
                    <Text
                      style={{
                        color: selected ? colors.accent : colors.muted,
                        fontSize: 12,
                        fontWeight: "600",
                      }}
                    >
                      {label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        )}
        ListEmptyComponent={
          <EmptyState
            icon="bookmark-outline"
            title="Henüz kayıtlı ilan yok"
            description="Keşfet ekranından ilgilendiğin staj ilanlarını kaydedip başvuru durumunu buradan izleyebilirsin."
          />
        }
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  header: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderBottomWidth: 1,
  },
  title: {
    fontSize: 20,
    fontWeight: "700",
  },
  sub: {
    marginTop: 2,
    fontSize: 13,
  },
  filterRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.md,
  },
  filterPill: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
    borderWidth: 1,
  },
  list: {
    padding: SPACING.lg,
  },
  quickStatusRow: {
    flexDirection: "row",
    gap: 8,
    paddingHorizontal: 4,
  },
  statusChip: {
    flex: 1,
    paddingVertical: 7,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    alignItems: "center",
  },
});
