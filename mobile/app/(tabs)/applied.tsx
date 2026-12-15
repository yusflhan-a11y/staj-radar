import { router, useFocusEffect } from "expo-router";
import React, { useCallback } from "react";
import { FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { EmptyState } from "@/components/EmptyState";
import { JobCard } from "@/components/JobCard";
import { useAppConfig } from "@/context/AppConfigContext";
import { useBookmarks } from "@/context/BookmarksContext";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";

export default function AppliedScreen() {
  const { colors } = useTheme();
  const { apiUrl, previewMode } = useAppConfig();
  const {
    savedMap,
    appliedList,
    toggleSave,
    toggleApplied,
    setStatus,
    refreshAppliedJobs,
  } = useBookmarks();

  useFocusEffect(
    useCallback(() => {
      if (!previewMode) {
        refreshAppliedJobs(apiUrl).catch(() => {});
      }
    }, [apiUrl, previewMode, refreshAppliedJobs])
  );

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: colors.bg }]} edges={["top"]}>
      <View style={[styles.header, { borderBottomColor: colors.line }]}>
        <Text style={[styles.title, { color: colors.ink }]}>Başvurulan İlanlar</Text>
        <Text style={[styles.sub, { color: colors.muted }]}>
          Başvuru yaptığın {appliedList.length} ilan
        </Text>
      </View>

      <FlatList
        data={appliedList}
        keyExtractor={(entry) => String(entry.job.id)}
        contentContainerStyle={styles.list}
        ItemSeparatorComponent={() => <View style={{ height: 12 }} />}
        renderItem={({ item }) => (
          <View style={{ gap: 8 }}>
            <JobCard
              job={item.job}
              savedStatus={savedMap[item.job.id]?.status}
              isApplied={true}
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
              {(["applied", "interview"] as const).map((st) => {
                const selected = item.status === st;
                const label = st === "applied" ? "Başvuruldu" : "Mülakat";
                return (
                  <Pressable
                    key={st}
                    onPress={() => setStatus(item.job, st)}
                    style={[
                      styles.statusChip,
                      {
                        backgroundColor: selected ? colors.successBg : colors.surface,
                        borderColor: selected ? colors.successInk : colors.line,
                      },
                    ]}
                  >
                    <Text
                      style={{
                        color: selected ? colors.successInk : colors.muted,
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
            icon="checkmark-circle-outline"
            title="Henüz başvurulan ilan yok"
            description="İlan kartlarındaki kaydet simgesinin altındaki onay ikonuna basarak başvurduklarını burada listeleyebilirsin."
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
