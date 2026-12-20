import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useState } from "react";
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";
import {
  EXPIRED_DAYS_OPTIONS,
  getDefaultSortForTab,
  getSortOptionsForTab,
  SORT_LABELS,
} from "@/services/filters";
import { CANDIDATE_LEVELS, SAMPLE_FILTER_OPTIONS } from "@/services/sampleData";
import { RADIUS, SPACING } from "@/theme/tokens";
import { useTheme } from "@/theme/ThemeContext";
import { FilterOptionsResponse, FilterState } from "@/types/job";

interface FilterSheetProps {
  visible: boolean;
  tab: "active" | "expired";
  filters: FilterState;
  filterOptions?: FilterOptionsResponse | null;
  onClose: () => void;
  onApply: (next: FilterState) => void;
}

export function FilterSheet({
  visible,
  tab,
  filters,
  filterOptions,
  onClose,
  onApply,
}: FilterSheetProps) {
  const { colors } = useTheme();
  const [draft, setDraft] = useState<FilterState>(filters);

  useEffect(() => {
    if (visible) setDraft(filters);
  }, [visible, filters]);

  const effectiveOptions = filterOptions ?? SAMPLE_FILTER_OPTIONS;
  const cities =
    effectiveOptions.cities.length > 0
      ? effectiveOptions.cities
      : SAMPLE_FILTER_OPTIONS.cities;
  const workModels =
    effectiveOptions.work_models.length > 0
      ? effectiveOptions.work_models
      : SAMPLE_FILTER_OPTIONS.work_models;
  const jobTypes =
    effectiveOptions.job_types.length > 0
      ? effectiveOptions.job_types
      : SAMPLE_FILTER_OPTIONS.job_types;
  const candidateLevels =
    filterOptions?.candidate_levels?.length
      ? filterOptions.candidate_levels
      : CANDIDATE_LEVELS;
  const platforms =
    effectiveOptions.platforms.length > 0
      ? effectiveOptions.platforms
      : SAMPLE_FILTER_OPTIONS.platforms;
  const sortOptions = getSortOptionsForTab(tab, effectiveOptions.sort_options);

  const resetDraft = () => {
    setDraft({
      ...draft,
      city: "",
      includeNationwide: true,
      workModel: "",
      jobType: "",
      candidateLevel: "",
      platform: "",
      sort: getDefaultSortForTab(tab),
      days: 30,
    });
  };

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={[styles.sheet, { backgroundColor: colors.surface, borderColor: colors.line }]}>
          <View style={[styles.sheetHeader, { borderBottomColor: colors.line }]}>
            <Text style={[styles.sheetTitle, { color: colors.ink }]}>Filtreler</Text>
            <Pressable onPress={onClose} hitSlop={10}>
              <Ionicons name="close" size={22} color={colors.ink} />
            </Pressable>
          </View>

          <ScrollView contentContainerStyle={styles.sheetBody}>
            {tab === "expired" && (
              <View style={styles.section}>
                <Text style={[styles.label, { color: colors.muted }]}>Kapanma Aralığı</Text>
                <View style={styles.chipsWrap}>
                  {EXPIRED_DAYS_OPTIONS.map((d) => {
                    const active = draft.days === d;
                    return (
                      <Pressable
                        key={d}
                        onPress={() => setDraft({ ...draft, days: d })}
                        style={[
                          styles.chip,
                          {
                            backgroundColor: active ? colors.accent : colors.surfaceAlt,
                            borderColor: active ? colors.accent : colors.line,
                          },
                        ]}
                      >
                        <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                          Son {d} Gün
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
              </View>
            )}

            <View style={styles.section}>
              <Text style={[styles.label, { color: colors.muted }]}>Sıralama</Text>
              <View style={styles.chipsWrap}>
                {sortOptions.map((opt) => {
                  const active = (draft.sort || getDefaultSortForTab(tab)) === opt;
                  return (
                    <Pressable
                      key={opt}
                      onPress={() => setDraft({ ...draft, sort: opt })}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                        {SORT_LABELS[opt] ?? opt}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>

            <View style={styles.section}>
              <Text style={[styles.label, { color: colors.muted }]}>Platform</Text>
              <View style={styles.chipsWrap}>
                {platforms.map((plat) => {
                  const active = draft.platform === plat.name;
                  return (
                    <Pressable
                      key={plat.name}
                      onPress={() =>
                        setDraft({ ...draft, platform: active ? "" : plat.name })
                      }
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                        {tab === "active" ? `${plat.name} (${plat.count})` : plat.name}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>

            <View style={styles.section}>
              <Text style={[styles.label, { color: colors.muted }]}>Şehir</Text>
              <TextInput
                value={draft.city}
                onChangeText={(city) => setDraft({ ...draft, city })}
                placeholder="Şehir yazın (ör. İstanbul, Ankara)"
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
              <View style={styles.chipsWrap}>
                {cities.map((city) => {
                  const active =
                    draft.city.trim().toLocaleLowerCase("tr-TR") ===
                    city.toLocaleLowerCase("tr-TR");
                  return (
                    <Pressable
                      key={city}
                      onPress={() => setDraft({ ...draft, city: active ? "" : city })}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                        {city}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>

              <View style={styles.switchRow}>
                <Text style={{ color: colors.ink, fontSize: 14, flex: 1 }}>
                  Tüm Türkiye ilanlarını dahil et
                </Text>
                <Switch
                  value={draft.includeNationwide}
                  onValueChange={(includeNationwide) => setDraft({ ...draft, includeNationwide })}
                  trackColor={{ true: colors.accent, false: colors.lineStrong }}
                />
              </View>
            </View>

            <View style={styles.section}>
              <Text style={[styles.label, { color: colors.muted }]}>Çalışma Şekli</Text>
              <View style={styles.chipsWrap}>
                {workModels.map((wm) => {
                  const active = draft.workModel === wm;
                  return (
                    <Pressable
                      key={wm}
                      onPress={() => setDraft({ ...draft, workModel: active ? "" : wm })}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                        {wm}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>

            <View style={styles.section}>
              <Text style={[styles.label, { color: colors.muted }]}>Aday Seviyesi</Text>
              <View style={styles.chipsWrap}>
                <Pressable
                  onPress={() => setDraft({ ...draft, candidateLevel: "" })}
                  style={[
                    styles.chip,
                    {
                      backgroundColor: !draft.candidateLevel ? colors.accent : colors.surfaceAlt,
                      borderColor: !draft.candidateLevel ? colors.accent : colors.line,
                    },
                  ]}
                >
                  <Text
                    style={{
                      color: !draft.candidateLevel ? colors.accentInk : colors.ink,
                      fontSize: 13,
                    }}
                  >
                    Tümü
                  </Text>
                </Pressable>
                {candidateLevels.map((level) => {
                  const active = draft.candidateLevel === level;
                  return (
                    <Pressable
                      key={level}
                      onPress={() =>
                        setDraft({ ...draft, candidateLevel: active ? "" : level })
                      }
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                        {level}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>

            <View style={styles.section}>
              <Text style={[styles.label, { color: colors.muted }]}>İlan Türü</Text>
              <View style={styles.chipsWrap}>
                {jobTypes.map((jt) => {
                  const active = draft.jobType === jt;
                  return (
                    <Pressable
                      key={jt}
                      onPress={() => setDraft({ ...draft, jobType: active ? "" : jt })}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.accent : colors.surfaceAlt,
                          borderColor: active ? colors.accent : colors.line,
                        },
                      ]}
                    >
                      <Text style={{ color: active ? colors.accentInk : colors.ink, fontSize: 13 }}>
                        {jt}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>
          </ScrollView>

          <View style={[styles.sheetFooter, { borderTopColor: colors.line }]}>
            <Pressable
              onPress={resetDraft}
              style={[styles.footerBtn, { borderColor: colors.lineStrong, borderWidth: 1 }]}
            >
              <Text style={{ color: colors.ink, fontWeight: "600" }}>Temizle</Text>
            </Pressable>
            <Pressable
              onPress={() => {
                onApply(draft);
                onClose();
              }}
              style={[styles.footerBtn, { backgroundColor: colors.accent, flex: 1.5 }]}
            >
              <Text style={{ color: colors.accentInk, fontWeight: "600" }}>Uygula</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(11, 15, 20, 0.55)",
    justifyContent: "flex-end",
  },
  sheet: {
    maxHeight: "86%",
    borderTopLeftRadius: 22,
    borderTopRightRadius: 22,
    borderTopWidth: 1,
  },
  sheetHeader: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.lg,
    borderBottomWidth: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  sheetTitle: {
    fontSize: 18,
    fontWeight: "700",
  },
  sheetBody: {
    padding: SPACING.lg,
    gap: 22,
  },
  section: {
    gap: 10,
  },
  label: {
    fontSize: 12,
    fontWeight: "700",
    textTransform: "uppercase",
    letterSpacing: 0.6,
  },
  input: {
    height: 44,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    paddingHorizontal: 12,
    fontSize: 14,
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
  switchRow: {
    marginTop: 4,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  sheetFooter: {
    padding: SPACING.lg,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 12,
  },
  footerBtn: {
    flex: 1,
    height: 46,
    borderRadius: RADIUS.sm,
    alignItems: "center",
    justifyContent: "center",
  },
});
