import React, { useEffect, useState } from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import { useTheme } from "@/theme/ThemeContext";

function initials(name: string): string {
  const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0] ?? ""}${parts[1][0] ?? ""}`.toLocaleUpperCase("tr-TR");
  }
  return String(parts[0] ?? "?").slice(0, 2).toLocaleUpperCase("tr-TR");
}

interface CompanyLogoProps {
  logoUrl: string | null;
  companyName: string;
  size?: number;
}

export function CompanyLogo({ logoUrl, companyName, size = 44 }: CompanyLogoProps) {
  const { colors } = useTheme();
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    setBroken(false);
  }, [logoUrl]);

  const valid = Boolean(logoUrl && (logoUrl.startsWith("http://") || logoUrl.startsWith("https://")));

  return (
    <View
      style={[
        styles.wrap,
        {
          width: size,
          height: size,
          borderColor: colors.line,
          backgroundColor: valid && !broken ? "#FFFFFF" : colors.accentSoft,
        },
      ]}
    >
      {valid && !broken ? (
        <Image
          source={{ uri: logoUrl as string }}
          style={styles.img}
          resizeMode="contain"
          onError={() => setBroken(true)}
        />
      ) : (
        <Text style={[styles.initials, { color: colors.accent }]}>{initials(companyName)}</Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    borderRadius: 11,
    borderWidth: 1,
    overflow: "hidden",
    alignItems: "center",
    justifyContent: "center",
  },
  img: {
    width: "82%",
    height: "82%",
  },
  initials: {
    fontSize: 13,
    fontWeight: "700",
  },
});
