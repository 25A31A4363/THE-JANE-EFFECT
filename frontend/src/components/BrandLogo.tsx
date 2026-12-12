import React from "react";

interface BrandLogoProps {
  compact?: boolean;
  showTagline?: boolean;
  size?: number;
}

export const CrimsonSpiralMark: React.FC<{ size?: number }> = ({ size = 38 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 64 64"
    fill="none"
    aria-hidden="true"
    style={{ flexShrink: 0 }}
  >
    <path
      d="M33 31c0-3.2 2.8-5.6 5.9-5.2 4.2.5 6.8 4.4 6.2 8.7-.9 6.3-6.8 10.6-13.2 9.8-8.6-1-14.6-8.9-13.5-17.6C19.8 15.8 29.8 8.4 40.6 9.8c9.2 1.2 16.4 8.2 18 17"
      stroke="#D90416"
      strokeWidth="3.4"
      strokeLinecap="round"
    />
    <path
      d="M12.5 39.5C10.2 31.8 12.6 22.8 18.8 17c7.6-7 19.6-7.6 27.9-1.2"
      stroke="#D90416"
      strokeWidth="2.1"
      strokeLinecap="round"
      opacity="0.72"
    />
    <path
      d="M47 44.5c-6.2 7-16.8 9.2-25.2 5"
      stroke="#A80010"
      strokeWidth="2.3"
      strokeLinecap="round"
      opacity="0.85"
    />
    <circle cx="33.5" cy="31.5" r="2.6" fill="#D90416" />
  </svg>
);

export const BrandLogo: React.FC<BrandLogoProps> = ({ compact = false, showTagline = true, size }) => (
  <div style={{ display: "inline-flex", alignItems: "center", gap: compact ? "0.6rem" : "0.85rem" }}>
    <CrimsonSpiralMark size={size ?? (compact ? 30 : 38)} />
    <div style={{ display: "flex", flexDirection: "column", lineHeight: 1.15 }}>
      <span
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: compact ? "0.9rem" : "1.08rem",
          fontWeight: 700,
          letterSpacing: "0.06em",
          color: "#FFFFFF",
          whiteSpace: "nowrap",
        }}
      >
        THE JANE EFFECT
      </span>
      {showTagline && (
        <span
          className="brand-tagline"
          style={{
            fontSize: compact ? "0.52rem" : "0.6rem",
            letterSpacing: compact ? "0.14em" : "0.24em",
            color: "#A0A0A0",
            marginTop: "0.18rem",
            whiteSpace: "nowrap",
          }}
        >
          EVIDENCE · ANALYSIS · TRUTH
        </span>
      )}
    </div>
  </div>
);
