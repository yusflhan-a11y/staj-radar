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
  coral: string;
  warnBg: string;
  warnInk: string;
  dangerBg: string;
  dangerInk: string;
  successBg: string;
  successInk: string;
}

export const LIGHT_PALETTE: ThemePalette = {
  bg: "#F4F6FC",
  surface: "#FFFFFF",
  surfaceAlt: "#EDF1FA",
  ink: "#161D36",
  muted: "#5D6785",
  line: "rgba(46, 58, 140, 0.10)",
  lineStrong: "rgba(46, 58, 140, 0.18)",
  accent: "#3142A8",
  accentSoft: "#EEF0FF",
  accentInk: "#FFFFFF",
  coral: "#FF6B4A",
  warnBg: "#FFF7E6",
  warnInk: "#B45309",
  dangerBg: "#FEF2F2",
  dangerInk: "#DC2626",
  successBg: "#E7FAF3",
  successInk: "#057A55",
};

export const DARK_PALETTE: ThemePalette = {
  bg: "#0C1021",
  surface: "#141A31",
  surfaceAlt: "#1B2340",
  ink: "#EEF2FF",
  muted: "#9AA6C9",
  line: "rgba(154, 166, 201, 0.14)",
  lineStrong: "rgba(154, 166, 201, 0.24)",
  accent: "#7C8CFF",
  accentSoft: "rgba(124, 140, 255, 0.16)",
  accentInk: "#0C1021",
  coral: "#FF7F63",
  warnBg: "rgba(245, 158, 11, 0.14)",
  warnInk: "#FCD34D",
  dangerBg: "rgba(239, 68, 68, 0.14)",
  dangerInk: "#FCA5A5",
  successBg: "rgba(16, 185, 129, 0.16)",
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
  sm: 10,
  md: 14,
  lg: 18,
  pill: 999,
} as const;
