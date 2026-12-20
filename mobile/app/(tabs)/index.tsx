import { Ionicons } from "@expo/vector-icons";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { router } from "expo-router";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { BrandMark } from "@/components/BrandMark";
import { EmptyState } from "@/components/EmptyState";
import { FilterSheet } from "@/components/FilterSheet";
import { JobCard } from "@/components/JobCard";
import { NotificationPromptCard } from "@/components/NotificationPromptCard";
import { useAppConfig } from "@/context/AppConfigContext";
import { useBookmarks } from "@/context/BookmarksContext";
import { useNotifications } from "@/context/NotificationsContext";
import { fetchCategories, fetchFilters, fetchJobs } from "@/services/api";
import {
  countActiveFilters,
  createInitialFilters,
  filterAndSortPreviewJobs,
  mapSortForTab,
} from "@/services/filters";
import {
  SAMPLE_CATEGORIES,
  SAMPLE_FILTER_OPTIONS,
  SAMPLE_JOBS,
} from "@/services/sampleData";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";
import {
  CategoryItem,
  FilterOptionsResponse,
  FilterState,
  JobSummary,
} from "@/types/job";

const FILTERS_STORAGE_KEY = "staj-radar-mobile-filters";

export default function ExploreScreen() {
  const { colors, resolvedTheme, toggleQuick } = useTheme();
  const { apiUrl, previewMode, setPreviewMode } = useAppConfig();
  const { prefs: notificationPrefs, syncWithFilters } = useNotifications();
  const {
    savedMap,
    appliedMap,
    notesMap,
    hiddenMap,
    toggleSave,
    toggleApplied,
    hideJob,
    clearHiddenJobs,
  } = useBookmarks();

  const [tab, setTab] = useState<"active" | "expired">("active");
  const [filters, setFilters] = useState<FilterState>(() => createInitialFilters("active"));
  const [filtersHydrated, setFiltersHydrated] = useState(false);
  const [debouncedQ, setDebouncedQ] = useState("");
  const [filterSheetVisible, setFilterSheetVisible] = useState(false);

  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [filterOptions, setFilterOptions] = useState<FilterOptionsResponse>(
    SAMPLE_FILTER_OPTIONS
  );
  const [totalJobs, setTotalJobs] = useState(0);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    AsyncStorage.getItem(FILTERS_STORAGE_KEY)
      .then((raw) => {
        if (!raw) return;
        const parsed = JSON.parse(raw) as Partial<FilterState>;
        const defaults = createInitialFilters("active");
        setFilters({
          department: typeof parsed.department === "string" ? parsed.department : defaults.department,
          city: typeof parsed.city === "string" ? parsed.city : defaults.city,
          includeNationwide:
            typeof parsed.includeNationwide === "boolean"
              ? parsed.includeNationwide
              : defaults.includeNationwide,
          workModel: typeof parsed.workModel === "string" ? parsed.workModel : defaults.workModel,
          jobType: typeof parsed.jobType === "string" ? parsed.jobType : defaults.jobType,
          candidateLevel:
            typeof parsed.candidateLevel === "string"
              ? parsed.candidateLevel
              : defaults.candidateLevel,
          platform: typeof parsed.platform === "string" ? parsed.platform : defaults.platform,
          sort: typeof parsed.sort === "string" ? mapSortForTab(parsed.sort, "active") : defaults.sort,
          days: typeof parsed.days === "number" ? parsed.days : defaults.days,
          q: "",
        });
      })
      .catch(() => {})
      .finally(() => setFiltersHydrated(true));
  }, []);

  useEffect(() => {
    if (!filtersHydrated) return;
    const toPersist = {
      department: filters.department,
      city: filters.city,
      includeNationwide: filters.includeNationwide,
      workModel: filters.workModel,
      jobType: filters.jobType,
      candidateLevel: filters.candidateLevel,
      platform: filters.platform,
      sort: filters.sort,
      days: filters.days,
    };
    AsyncStorage.setItem(FILTERS_STORAGE_KEY, JSON.stringify(toPersist)).catch(() => {});
    if (notificationPrefs.enabled && notificationPrefs.newJobAlerts) {
      syncWithFilters(filters).catch(() => {});
    }
  }, [
    filtersHydrated,
    filters.department,
    filters.city,
    filters.includeNationwide,
    filters.workModel,
    filters.jobType,
    filters.candidateLevel,
    filters.platform,
    filters.sort,
    filters.days,
    notificationPrefs.enabled,
    notificationPrefs.newJobAlerts,
    syncWithFilters,
  ]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQ(filters.q);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [filters.q]);

  const activeFilterCount = useMemo(
    () => countActiveFilters(filters, tab),
    [filters, tab]
  );

  const loadMeta = useCallback(async () => {
    if (previewMode) {
      setCategories(SAMPLE_CATEGORIES.categories);
      setFilterOptions(SAMPLE_FILTER_OPTIONS);
      return;
    }
    const [catResult, filterResult] = await Promise.allSettled([
      fetchCategories(apiUrl),
      fetchFilters(apiUrl),
    ]);
    if (catResult.status === "fulfilled") {
      setCategories(catResult.value.categories);
    }
    if (filterResult.status === "fulfilled") {
      setFilterOptions(filterResult.value);
    } else {
      setFilterOptions(SAMPLE_FILTER_OPTIONS);
    }
  }, [apiUrl, previewMode]);

  const loadJobsPage = useCallback(
    async (targetPage: number, mode: "initial" | "refresh" | "more") => {
      if (mode === "initial") setLoading(true);
      if (mode === "refresh") setRefreshing(true);
      if (mode === "more") setLoadingMore(true);
      setErrorMsg(null);

      if (previewMode) {
        const list = filterAndSortPreviewJobs(SAMPLE_JOBS, filters, tab, debouncedQ);
        setJobs(list);
        setTotalJobs(list.length);
        setHasNext(false);
        setLoading(false);
        setRefreshing(false);
        setLoadingMore(false);
        return;
      }

      try {
        const res = await fetchJobs({
          baseUrl: apiUrl,
          tab,
          department: filters.department || undefined,
          city: filters.city || undefined,
          includeNationwide: filters.includeNationwide,
          workModel: filters.workModel || undefined,
          jobType: filters.jobType || undefined,
          candidate_level: filters.candidateLevel || undefined,
          platform: filters.platform || undefined,
          sort: filters.sort || undefined,
          days: tab === "expired" ? filters.days : undefined,
          q: debouncedQ || undefined,
          page: targetPage,
          limit: 20,
        });
        setJobs((prev) => (targetPage === 1 ? res.items : [...prev, ...res.items]));
        setTotalJobs(res.total);
        setHasNext(res.has_next);
        setPage(targetPage);
      } catch (err) {
        setErrorMsg(
          err instanceof Error
            ? `${err.message} (${apiUrl})`
            : `API sunucusuna ulaşılamadı (${apiUrl})`
        );
        if (targetPage === 1) {
          setJobs([]);
          setTotalJobs(0);
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
        setLoadingMore(false);
      }
    },
    [
      apiUrl,
      previewMode,
      tab,
      filters.department,
      filters.city,
      filters.includeNationwide,
      filters.workModel,
      filters.jobType,
      filters.candidateLevel,
      filters.platform,
      filters.sort,
      filters.days,
      debouncedQ,
    ]
  );

  useEffect(() => {
    loadMeta();
  }, [loadMeta]);

  useEffect(() => {
    if (!filtersHydrated) return;
    loadJobsPage(1, "initial");
  }, [filtersHydrated, loadJobsPage]);

  const hiddenCount = useMemo(() => Object.keys(hiddenMap).length, [hiddenMap]);
  const visibleJobs = useMemo(
    () => jobs.filter((job) => !hiddenMap[job.id]),
    [jobs, hiddenMap]
  );

  const handleTabChange = (nextTab: "active" | "expired") => {
    if (nextTab === tab) return;
    setTab(nextTab);
    setFilters((prev) => ({
      ...prev,
      sort: mapSortForTab(prev.sort, nextTab),
    }));
    setPage(1);
  };

  const renderHeader = () => (
    <View style={styles.listHeader}>
      {/* Segmented Control */}
      <View style={[styles.segmented, { backgroundColor: colors.surfaceAlt, borderColor: colors.line }]}>
        {(["active", "expired"] as const).map((t) => {
          const active = tab === t;
          return (
            <Pressable
              key={t}
              onPress={() => handleTabChange(t)}
              style={[
                styles.segmentBtn,
                active && { backgroundColor: colors.surface },
              ]}
            >
              <Text
                style={{
                  color: active ? colors.ink : colors.muted,
                  fontWeight: active ? "700" : "500",
                  fontSize: 13,
                }}
              >
                {t === "active" ? "Aktif İlanlar" : "Geçmiş"}
              </Text>
            </Pressable>
          );
        })}
      </View>

      {/* Department Pills */}
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.deptScroll}
      >
        <Pressable
          onPress={() => setFilters((prev) => ({ ...prev, department: "" }))}
          style={[
            styles.deptPill,
            {
              backgroundColor: filters.department === "" ? colors.accent : colors.surface,
              borderColor: filters.department === "" ? colors.accent : colors.line,
            },
          ]}
        >
          <Text
            style={{
              color: filters.department === "" ? colors.accentInk : colors.ink,
              fontWeight: "600",
              fontSize: 13,
            }}
          >
            Tümü ({totalJobs})
          </Text>
        </Pressable>

        {categories.map((cat) => {
          const active = filters.department === cat.name;
          return (
            <Pressable
              key={cat.name}
              onPress={() =>
                setFilters((prev) => ({
                  ...prev,
                  department: prev.department === cat.name ? "" : cat.name,
                }))
              }
              style={[
                styles.deptPill,
                {
                  backgroundColor: active ? colors.accent : colors.surface,
                  borderColor: active ? colors.accent : colors.line,
                },
              ]}
            >
              <Text
                style={{
                  color: active ? colors.accentInk : colors.ink,
                  fontWeight: "600",
                  fontSize: 13,
                }}
              >
                {tab === "expired" ? cat.name : `${cat.name} (${cat.count})`}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      <NotificationPromptCard filters={filters} />

      {previewMode && (
        <View style={[styles.previewBanner, { backgroundColor: colors.warnBg }]}>
          <Text style={{ color: colors.warnInk, fontSize: 12.5, flex: 1 }}>
            Önizleme modu aktif (örnek ilanlar). Canlı API için Radar sekmesini kullanın.
          </Text>
          <Pressable onPress={() => setPreviewMode(false)}>
            <Text style={{ color: colors.warnInk, fontWeight: "700", fontSize: 12.5 }}>Canlıya geç</Text>
          </Pressable>
        </View>
      )}

      {hiddenCount > 0 && (
        <View
          style={[
            styles.hiddenBar,
            { backgroundColor: colors.surface, borderColor: colors.line },
          ]}
        >
          <Text style={{ color: colors.muted, fontSize: 12.5 }}>
            {hiddenCount} ilan gizlendi
          </Text>
          <Pressable onPress={clearHiddenJobs} hitSlop={8}>
            <Text style={{ color: colors.accent, fontWeight: "700", fontSize: 12.5 }}>
              Geri getir
            </Text>
          </Pressable>
        </View>
      )}
    </View>
  );

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: colors.bg }]} edges={["top"]}>
      {/* Top Bar */}
      <View style={[styles.topBar, { borderBottomColor: colors.line }]}>
        <View style={styles.brandWrap}>
          <BrandMark size={30} />
          <View>
            <Text style={[styles.brandTitle, { color: colors.ink }]}>Staj Radar</Text>
            <Text style={[styles.brandSub, { color: colors.muted }]}>
              {previewMode
                ? "Önizleme verisi"
                : `${totalJobs} ${tab === "expired" ? "kapanan ilan" : "aktif ilan"}`}
            </Text>
          </View>
        </View>

        <View style={styles.topActions}>
          <Pressable
            onPress={toggleQuick}
            accessibilityLabel="Temayı değiştir"
            style={[
              styles.iconBtn,
              { backgroundColor: colors.surface, borderColor: colors.line },
            ]}
          >
            <Ionicons
              name={resolvedTheme === "dark" ? "sunny-outline" : "moon-outline"}
              size={18}
              color={colors.ink}
            />
          </Pressable>

          <Pressable
            onPress={() => setFilterSheetVisible(true)}
            accessibilityLabel="Filtreler"
            style={[
              styles.filterBtn,
              {
                backgroundColor: activeFilterCount > 0 ? colors.accent : colors.surface,
                borderColor: activeFilterCount > 0 ? colors.accent : colors.line,
              },
            ]}
          >
            <Ionicons
              name="options-outline"
              size={17}
              color={activeFilterCount > 0 ? colors.accentInk : colors.ink}
            />
            <Text
              style={{
                color: activeFilterCount > 0 ? colors.accentInk : colors.ink,
                fontWeight: "600",
                fontSize: 13,
              }}
            >
              Filtre{activeFilterCount > 0 ? ` (${activeFilterCount})` : ""}
            </Text>
          </Pressable>
        </View>
      </View>

      {/* Search Bar */}
      <View style={styles.searchWrap}>
        <View
          style={[
            styles.searchBox,
            { backgroundColor: colors.surface, borderColor: colors.lineStrong },
          ]}
        >
          <Ionicons name="search-outline" size={17} color={colors.muted} />
          <TextInput
            value={filters.q}
            onChangeText={(q) => setFilters((prev) => ({ ...prev, q }))}
            placeholder="Pozisyon, şirket veya beceri ara..."
            placeholderTextColor={colors.muted}
            style={[styles.searchInput, { color: colors.ink }]}
            returnKeyType="search"
          />
          {filters.q.length > 0 && (
            <Pressable onPress={() => setFilters((prev) => ({ ...prev, q: "" }))} hitSlop={8}>
              <Ionicons name="close-circle" size={18} color={colors.muted} />
            </Pressable>
          )}
        </View>
      </View>

      {/* Job Feed */}
      <FlatList
        data={visibleJobs}
        keyExtractor={(item) => String(item.id)}
        contentContainerStyle={styles.listContent}
        ItemSeparatorComponent={() => <View style={{ height: 12 }} />}
        ListHeaderComponent={renderHeader}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => {
              loadMeta();
              loadJobsPage(1, "refresh");
            }}
            tintColor={colors.accent}
          />
        }
        onEndReachedThreshold={0.4}
        onEndReached={() => {
          if (!loadingMore && hasNext && !previewMode) {
            loadJobsPage(page + 1, "more");
          }
        }}
        renderItem={({ item }) => (
          <JobCard
            job={item}
            selectedDepartment={filters.department}
            savedStatus={savedMap[item.id]?.status}
            isApplied={Boolean(appliedMap[item.id])}
            hasNote={Boolean(notesMap[item.id]?.trim())}
            onToggleSave={() => toggleSave(item)}
            onToggleApplied={() => toggleApplied(item)}
            onHide={() => hideJob(item.id)}
            onPress={() =>
              router.push({
                pathname: "/job/[id]",
                params: { id: String(item.id) },
              })
            }
          />
        )}
        ListEmptyComponent={
          loading ? (
            <View style={{ paddingVertical: 48, alignItems: "center", gap: 10 }}>
              <ActivityIndicator size="large" color={colors.accent} />
              <Text style={{ color: colors.muted }}>İlanlar yükleniyor...</Text>
            </View>
          ) : errorMsg ? (
            <EmptyState
              icon="cloud-offline-outline"
              title="Backend API'ye bağlanılamadı"
              description={`${errorMsg}\nBilgisayarınızda 'python3 main.py --api --host 0.0.0.0' komutunun çalıştığından emin olun veya önizleme modunu deneyin.`}
              actionLabel="Yeniden dene"
              onAction={() => loadJobsPage(1, "initial")}
              secondaryLabel="Önizleme modunu aç"
              onSecondary={() => setPreviewMode(true)}
            />
          ) : (
            <EmptyState
              icon="filter-outline"
              title="Uygun ilan bulunamadı"
              description="Seçtiğiniz bölüm veya şehir filtresini temizleyip tekrar deneyin."
              actionLabel="Filtreleri sıfırla"
              onAction={() => setFilters(createInitialFilters(tab))}
            />
          )
        }
        ListFooterComponent={
          loadingMore ? (
            <View style={{ paddingVertical: 20, alignItems: "center" }}>
              <ActivityIndicator color={colors.accent} />
            </View>
          ) : (
            <View style={{ height: 24 }} />
          )
        }
      />

      <FilterSheet
        visible={filterSheetVisible}
        tab={tab}
        filters={filters}
        filterOptions={filterOptions}
        onClose={() => setFilterSheetVisible(false)}
        onApply={(next) => {
          setFilters(next);
          setPage(1);
        }}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
  },
  topBar: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderBottomWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  brandWrap: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  brandTitle: {
    fontSize: 17,
    fontWeight: "700",
  },
  brandSub: {
    fontSize: 12,
  },
  topActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  iconBtn: {
    width: 38,
    height: 38,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  filterBtn: {
    height: 38,
    paddingHorizontal: 12,
    borderRadius: 10,
    borderWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  searchWrap: {
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.md,
  },
  searchBox: {
    height: 44,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    paddingHorizontal: 12,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  searchInput: {
    flex: 1,
    fontSize: 14,
  },
  listContent: {
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.md,
  },
  listHeader: {
    gap: 12,
    marginBottom: 12,
  },
  segmented: {
    flexDirection: "row",
    padding: 4,
    borderRadius: RADIUS.md,
    borderWidth: 1,
  },
  segmentBtn: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: RADIUS.sm,
    alignItems: "center",
  },
  deptScroll: {
    gap: 8,
    paddingVertical: 2,
  },
  deptPill: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
    borderWidth: 1,
  },
  previewBanner: {
    padding: 10,
    borderRadius: RADIUS.sm,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  hiddenBar: {
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
  },
});
