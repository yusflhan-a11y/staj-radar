import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { StyleSheet, View } from "react-native";
import { useTheme } from "@/theme/ThemeContext";

export function BrandMark({ size = 30 }: { size?: number }) {
  const { colors } = useTheme();
  return (
    <View
      style={[
        styles.box,
        {
          width: size,
          height: size,
          borderRadius: Math.round(size * 0.26),
          backgroundColor: colors.accent,
        },
      ]}
    >
      <Ionicons name="radio-outline" size={Math.round(size * 0.62)} color={colors.accentInk} />
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    alignItems: "center",
    justifyContent: "center",
  },
});
