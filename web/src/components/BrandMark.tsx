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
      <defs>
        <linearGradient id="stajRadarBrandGrad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FF6B4A" />
          <stop offset="52%" stopColor="#9B3FD8" />
          <stop offset="100%" stopColor="#3142A8" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="url(#stajRadarBrandGrad)" />
      <path
        d="M9.5 22.5A9.2 9.2 0 0 1 22.5 9.5"
        stroke="#FFFFFF"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M13 19A4.24 4.24 0 0 1 19 13"
        stroke="#FFFFFF"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <circle cx="16.5" cy="16.5" r="2.1" fill="#FFFFFF" />
    </svg>
  );
}
