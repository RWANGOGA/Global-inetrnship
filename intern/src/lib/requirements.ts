// Course matching shared with the backend (app/domain/requirements.py):
// case, punctuation, "&" and a leading degree name ("BSc", "Bachelor of
// Science in") are ignored, so "BSc. Computer Science" matches "Computer Science".
const DEGREE_PREFIX =
  /^(?:(?:bachelor|bachelors|master|masters|diploma|certificate|degree)s?(?:\s+of\s+(?:science|arts))?(?:\s+(?:in|of))?\s+|(?:bsc|bs|ba|bed|bcom|bba|bit|bse|msc|ma|mba)\s+(?:in\s+)?)/;

export function normalizeCourse(value: string): string {
  let text = (value || "").toLowerCase().replace(/&/g, " and ");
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
