import React from "react";
import { AnimatePresence, motion } from "framer-motion";
import { resolveAvatarState } from "../services/avatarRegistry";

interface PatrickJaneAvatarProps {
  state: string;
  statusMessage?: string;
  compact?: boolean;
}

export const PatrickJaneAvatar: React.FC<PatrickJaneAvatarProps> = ({
  state,
  statusMessage,
  compact = false,
}) => {
  const meta = resolveAvatarState(state);
  const isActive = [
    "listening",
    "thinking",
    "reading",
    "observing",
    "analyzing",
    "searching",
    "connecting_clues",
  ].includes(meta.state);

  return (
    <div
      className="surface-panel"
      style={{
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        backgroundColor: "#080808",
        borderColor: meta.accent === "crimson" ? "rgba(217, 4, 22, 0.5)" : "var(--border-grey)",
      }}
      data-testid="patrick-jane-avatar"
      data-operational-state={meta.state}
    >
      <div
        style={{
          position: "relative",
          width: "100%",
          aspectRatio: compact ? "16 / 9" : "16 / 10",
          backgroundColor: "#080808",
          overflow: "hidden",
        }}
      >
        <AnimatePresence mode="wait">
          <motion.img
            key={meta.imageSrc}
            src={meta.imageSrc}
            alt={meta.imageAlt}
            initial={{ opacity: 0.35 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0.35 }}
            transition={{ duration: 0.25 }}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              objectPosition: "center 20%",
              filter: "grayscale(100%) contrast(1.08)",
              display: "block",
            }}
          />
        </AnimatePresence>
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            inset: 0,
            background:
              "linear-gradient(180deg, rgba(8,8,8,0.1) 0%, rgba(8,8,8,0.2) 60%, #080808 100%)",
            pointerEvents: "none",
          }}
        />
        <div
          style={{
            position: "absolute",
            bottom: "0.65rem",
            left: "0.85rem",
            right: "0.85rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.5rem",
          }}
        >
          <span
            className={isActive ? "badge badge-crimson" : "badge"}
            style={{ fontFamily: "var(--font-mono)", fontSize: "0.7rem" }}
          >
            <span
              aria-hidden="true"
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                backgroundColor: isActive ? "#D90416" : meta.state === "error" ? "#D90416" : "#A0A0A0",
              }}
            />
            {meta.label}
          </span>
          <span className="mono-meta" style={{ fontSize: "0.68rem" }}>
            Operational State
          </span>
        </div>
      </div>

      <div style={{ padding: "0.8rem 0.9rem", borderTop: "1px solid var(--border-subtle)" }}>
        <p
          style={{
            margin: 0,
            fontSize: "0.82rem",
            color: "var(--text-soft)",
            lineHeight: 1.45,
          }}
        >
          {statusMessage || meta.description}
        </p>
      </div>
    </div>
  );
};
