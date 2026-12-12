import type { AssistantState } from "../types/api";

export interface AvatarStateMeta {
  state: AssistantState;
  label: string;
  description: string;
  imageSrc: string;
  imageAlt: string;
  accent: "neutral" | "crimson" | "subtle";
}

const PORTRAITS = {
  idle: "/assets/portraits/hero-idle.jpg",
  thinking: "/assets/portraits/state-thinking.jpg",
  observing: "/assets/portraits/state-observing.jpg",
  responding: "/assets/portraits/state-responding.jpg",
};

export const AVATAR_STATE_REGISTRY: Record<AssistantState, AvatarStateMeta> = {
  idle: {
    state: "idle",
    label: "IDLE",
    description: "Calm and composed. Awaiting investigator instructions.",
    imageSrc: PORTRAITS.idle,
    imageAlt: "Patrick Jane operational avatar — calm and composed (idle)",
    accent: "neutral",
  },
  listening: {
    state: "listening",
    label: "LISTENING",
    description: "Attentive. Receiving investigator query.",
    imageSrc: PORTRAITS.idle,
    imageAlt: "Patrick Jane operational avatar — attentive expression (listening)",
    accent: "neutral",
  },
  thinking: {
    state: "thinking",
    label: "THINKING",
    description: "Thoughtful. Evaluating query against case records.",
    imageSrc: PORTRAITS.thinking,
    imageAlt: "Patrick Jane operational avatar — thoughtful expression (thinking)",
    accent: "crimson",
  },
  reading: {
    state: "reading",
    label: "READING_DOCUMENT",
    description: "Focused on document extraction and page boundaries.",
    imageSrc: PORTRAITS.observing,
    imageAlt: "Patrick Jane operational avatar — focused on a document",
    accent: "crimson",
  },
  observing: {
    state: "observing",
    label: "OBSERVING_IMAGE",
    description: "Examining scanned document material via OCR.",
    imageSrc: PORTRAITS.observing,
    imageAlt: "Patrick Jane operational avatar — carefully examining visual material",
    accent: "crimson",
  },
  analyzing: {
    state: "analyzing",
    label: "ANALYZING",
    description: "Concentrated. Extracting documented evidence and entities.",
    imageSrc: PORTRAITS.thinking,
    imageAlt: "Patrick Jane operational avatar — concentrated expression (analyzing)",
    accent: "crimson",
  },
  searching: {
    state: "searching",
    label: "SEARCHING",
    description: "Searching indexed case records via FTS5 and ChromaDB.",
    imageSrc: PORTRAITS.observing,
    imageAlt: "Patrick Jane operational avatar — searching case documents",
    accent: "crimson",
  },
  connecting_clues: {
    state: "connecting_clues",
    label: "CONNECTING_CLUES",
    description: "Observant. Checking documented cross-document relationships.",
    imageSrc: PORTRAITS.observing,
    imageAlt: "Patrick Jane operational avatar — observant expression (connecting clues)",
    accent: "crimson",
  },
  questioning: {
    state: "questioning",
    label: "QUESTIONING",
    description: "Curious and attentive. Requesting clarification.",
    imageSrc: PORTRAITS.thinking,
    imageAlt: "Patrick Jane operational avatar — attentive questioning expression",
    accent: "subtle",
  },
  uncertain: {
    state: "uncertain",
    label: "UNCERTAIN",
    description: "Thoughtful and cautious. Available records are insufficient.",
    imageSrc: PORTRAITS.thinking,
    imageAlt: "Patrick Jane operational avatar — cautious uncertain expression",
    accent: "subtle",
  },
  responding: {
    state: "responding",
    label: "RESPONDING",
    description: "Composed. Presenting source-verified findings.",
    imageSrc: PORTRAITS.responding,
    imageAlt: "Patrick Jane operational avatar — composed confident expression (responding)",
    accent: "neutral",
  },
  error: {
    state: "error",
    label: "ERROR",
    description: "Operational error encountered while processing request.",
    imageSrc: PORTRAITS.thinking,
    imageAlt: "Patrick Jane operational avatar — neutral concerned expression (error)",
    accent: "crimson",
  },
  case_solved: {
    state: "case_solved",
    label: "CASE_SOLVED",
    description: "Authorized investigator marked this case as solved.",
    imageSrc: PORTRAITS.responding,
    imageAlt: "Patrick Jane operational avatar — composed expression (case solved)",
    accent: "neutral",
  },
  case_closed: {
    state: "case_closed",
    label: "CASE_CLOSED",
    description: "Authorized investigator marked this case as closed.",
    imageSrc: PORTRAITS.responding,
    imageAlt: "Patrick Jane operational avatar — subtle satisfied expression (case closed)",
    accent: "neutral",
  },
};

const STATE_ALIAS_MAP: Record<string, AssistantState> = {
  READING_DOCUMENT: "reading",
  OBSERVING_IMAGE: "observing",
  IDLE: "idle",
  LISTENING: "listening",
  THINKING: "thinking",
  ANALYZING: "analyzing",
  SEARCHING: "searching",
  CONNECTING_CLUES: "connecting_clues",
  QUESTIONING: "questioning",
  UNCERTAIN: "uncertain",
  RESPONDING: "responding",
  ERROR: "error",
  CASE_SOLVED: "case_solved",
  CASE_CLOSED: "case_closed",
};

export function resolveAvatarState(rawState?: string | null): AvatarStateMeta {
  if (!rawState) return AVATAR_STATE_REGISTRY.idle;
  const normalized = STATE_ALIAS_MAP[rawState] || (rawState.toLowerCase() as AssistantState);
  return AVATAR_STATE_REGISTRY[normalized] ?? AVATAR_STATE_REGISTRY.idle;
}
