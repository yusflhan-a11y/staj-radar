import React from "react";

interface BrandMarkProps {
  size?: number;
}

export function BrandMark({ size = 28 }: BrandMarkProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      style={{ flexShrink: 0 }}
    >
      <rect
        width="32"
        height="32"
        rx="8"
        fill="var(--accent)"
      />
      <path
        d="M9.5 22.5A9.2 9.2 0 0 1 22.5 9.5"
        stroke="var(--accent-ink)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M13 19A4.24 4.24 0 0 1 19 13"
        stroke="var(--accent-ink)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <circle cx="16.5" cy="16.5" r="2.1" fill="var(--accent-ink)" />
    </svg>
  );
}
