/**
 * Study mode (D-044): progress layer and sounds off, switches hidden, for the face-validity study.
 * Turned on by `?study=1` on any page and kept in this browser until `?study=0`.
 */
const KEY = "quorum.study";

function read(): boolean {
  try {
    const flag = new URLSearchParams(window.location.search).get("study");
    if (flag === "1") localStorage.setItem(KEY, "on");
    if (flag === "0") localStorage.removeItem(KEY);
    return localStorage.getItem(KEY) === "on";
  } catch {
    return false;
  }
}

/** Read once when the app loads; a change needs a reload, like the study laptop's start link. */
export const STUDY_MODE = read();
