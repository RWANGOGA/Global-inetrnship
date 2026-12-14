// One vocabulary for the hiring pipeline across the Applicants screens.
export const FLOW = ["applied", "screening", "shortlist", "interview", "offer", "hired"] as const;
export const BOARD_STAGES = [...FLOW, "rejected"] as const;

export const STAGE_LABEL: Record<string, string> = {
  applied: "New",
  screening: "In review",
  shortlist: "Shortlisted",
  interview: "Interview",
  offer: "Offer",
  hired: "Hired",
  rejected: "Not selected",
  withdrawn: "Withdrawn",
};

export const STAGE_TAG: Record<string, string> = {
  applied: "tg blue",
  screening: "tg gold",
  shortlist: "tg purple",
  interview: "tg purple",
  offer: "tg green",
  hired: "tg green",
  rejected: "tg red",
  withdrawn: "tg",
};

// What the button says when moving an applicant INTO a stage.
export const MOVE_LABEL: Record<string, string> = {
  screening: "Start review",
  shortlist: "Shortlist",
  interview: "Move to interview",
  offer: "Move to offer",
  hired: "Mark as hired",
  rejected: "Not selected",
};

/** Next stages an employer can choose — the candidate alone withdraws. */
export function employerMoves(next: string[]): string[] {
  return next.filter((s) => s !== "withdrawn");
}

export function initials(name: string): string {
  const parts = (name || "?").trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] || "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

export function shortDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? "—" : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
