export interface ThemePalette {
  bg: string;
  surface: string;
  surfaceAlt: string;
  ink: string;
  muted: string;
  line: string;
  lineStrong: string;
  accent: string;
  accentSoft: string;
  accentInk: string;
  warnBg: string;
  warnInk: string;
  dangerBg: string;
  dangerInk: string;
  successBg: string;
  successInk: string;
}

export const LIGHT_PALETTE: ThemePalette = {
  bg: "#F8F9FA",
  surface: "#FFFFFF",
  surfaceAlt: "#EFF2F5",
  ink: "#111820",
  muted: "#52606D",
  line: "rgba(17, 24, 32, 0.10)",
  lineStrong: "rgba(17, 24, 32, 0.20)",
  accent: "#0B6E75",
  accentSoft: "#E4F3F4",
  accentInk: "#FFFFFF",
  warnBg: "#FEF3C7",
  warnInk: "#92400E",
  dangerBg: "#FEF2F2",
  dangerInk: "#B42318",
  successBg: "#ECFDF5",
  successInk: "#065F46",
};

export const DARK_PALETTE: ThemePalette = {
  bg: "#0B0F14",
  surface: "#131A22",
  surfaceAlt: "#1B2430",
  ink: "#F1F5F9",
  muted: "#94A3B8",
  line: "rgba(241, 245, 249, 0.10)",
  lineStrong: "rgba(241, 245, 249, 0.20)",
  accent: "#2DD4BF",
  accentSoft: "rgba(45, 212, 191, 0.14)",
  accentInk: "#062426",
  warnBg: "rgba(245, 158, 11, 0.14)",
  warnInk: "#FCD34D",
  dangerBg: "rgba(239, 68, 68, 0.14)",
  dangerInk: "#FCA5A5",
  successBg: "rgba(16, 185, 129, 0.14)",
  successInk: "#6EE7B7",
};

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
} as const;

export const RADIUS = {
  sm: 8,
  md: 12,
  lg: 16,
  pill: 999,
} as const;
