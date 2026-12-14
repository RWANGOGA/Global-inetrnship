// Course matching shared with the backend (app/domain/requirements.py):
// case, punctuation, "&" and a leading degree name ("BSc", "Bachelor of
// Science in") are ignored, so "BSc. Computer Science" matches "Computer Science".
const DEGREE_PREFIX =
  /^(?:(?:bachelor|bachelors|master|masters|diploma|certificate|degree)s?(?:\s+of\s+(?:science|arts))?(?:\s+(?:in|of))?\s+|(?:bsc|bs|ba|bed|bcom|bba|bit|bse|msc|ma|mba)\s+(?:in\s+)?)/;

/** Drops resume notes like "(third year)" or "| expected graduation 2028". */
export function cleanCourseName(value: string): string {
  let text = (value || "").split(/\s*[|•·;]\s*|\s+[-–—]\s+/)[0];
  text = text.replace(/\(.*?(\)|$)/g, " ");
  text = text.replace(/\b(?:year\s*\d|\d(?:st|nd|rd|th)\s*year|(?:first|second|third|fourth|final)\s+year|expected.*|graduat.*|\d{4})\b/gi, " ");
  return text.replace(/\s+/g, " ").replace(/^[\s,.\-()]+|[\s,.\-()]+$/g, "");
}

export function normalizeCourse(value: string): string {
  let text = cleanCourseName(value).toLowerCase().replace(/&/g, " and ");
  text = text.replace(/[.\-,/()]+/g, " ").replace(/\s+/g, " ").trim();
  text = text.replace(/^([bm])\s(sc|a|com|ed)\b/, "$1$2");
  let previous = "";
  while (previous !== text) {
    previous = text;
    text = text.replace(DEGREE_PREFIX, "").trim();
  }
  return text;
}

export function courseMatches(studentCourse: string, accepted: string[]): boolean {
  const mine = normalizeCourse(studentCourse);
  return !!mine && accepted.some((c) => c && normalizeCourse(c) === mine);
}

// Document labels <-> upload types, same table as the backend.
export const DOC_LABELS: Record<string, string> = {
  transcript: "Transcript",
  student_id: "Student ID",
  national_id: "National ID",
  recommendation: "Recommendation letter",
  portfolio: "Portfolio",
  testimonial: "Testimonial",
  cv: "CV",
  writing_sample: "Writing sample",
};

const DOC_ALIASES: Record<string, string> = {
  recommendation_letter: "recommendation",
  reference_letter: "recommendation",
  letter_of_recommendation: "recommendation",
  resume: "cv",
  curriculum_vitae: "cv",
  cv_resume: "cv",
  academic_transcript: "transcript",
  transcripts: "transcript",
  student_id_card: "student_id",
  national_id_card: "national_id",
  nin: "national_id",
};

export function docKey(label: string): string | null {
  const slug = (label || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (slug in DOC_LABELS) return slug;
  return DOC_ALIASES[slug] ?? null;
}

/** Upload types a placement needs (its documents plus the testimonial rule). */
export function requiredDocKeys(p: { docs: string[]; testimonial: boolean }): string[] {
  const keys: string[] = [];
  for (const d of p.docs || []) {
    const k = docKey(d);
    if (k && !keys.includes(k)) keys.push(k);
  }
  if (p.testimonial && !keys.includes("testimonial")) keys.push("testimonial");
  return keys;
}

export type DocState = "ok" | "rejected" | "missing";

/** Same rule as the server: an upload counts unless it was rejected. */
export function docState(key: string, uploads: { name: string; status: string }[]): DocState {
  const mine = uploads.filter((u) => docKey(u.name) === key && u.status !== "missing");
  if (mine.some((u) => u.status !== "rejected")) return "ok";
  return mine.length ? "rejected" : "missing";
}
