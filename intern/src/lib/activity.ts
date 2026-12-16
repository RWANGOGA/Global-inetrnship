// Should background refreshes hit the server right now?
//
// The database (Neon) only sleeps after 5 quiet minutes and bills every
// minute it's awake. A dashboard left open in a background tab, or on a desk
// overnight, used to poll forever and keep it awake around the clock. Timers
// now ask this first: refresh only while the tab is visible and someone has
// touched the page recently. Activity is tracked by AppContext ("bw:lastActivity").
const KEY = "bw:lastActivity";
export const ACTIVE_WINDOW_MS = 10 * 60 * 1000;

export function lastActivity(): number {
  try {
    return Number(window.localStorage.getItem(KEY)) || 0;
  } catch {
    return 0;
  }
}

export function userIsActive(windowMs = ACTIVE_WINDOW_MS): boolean {
  if (typeof document === "undefined") return false;
  if (document.visibilityState !== "visible") return false;
  const last = lastActivity();
  return last === 0 || Date.now() - last < windowMs;
}
