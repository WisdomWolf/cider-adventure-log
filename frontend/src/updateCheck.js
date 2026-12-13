// Keep home-screen installs on the latest build. Phones can keep showing an
// old copy of the app long after a deploy, so when the app starts or comes
// back to the foreground, ask the server which build is current and reload
// if it's a different one.

const ENTRY = /\/assets\/index-[\w-]+\.js/;
const RELOADED_FOR = "cask-and-cup:reloaded-for";
const MIN_INTERVAL_MS = 60 * 1000;
let lastCheck = 0;

function runningEntry() {
  const script = document.querySelector('script[type="module"][src*="/assets/index-"]');
  return script?.getAttribute("src")?.match(ENTRY)?.[0] || null;
}

async function checkForUpdate() {
  const current = runningEntry();
  if (!current) return; // Dev server: nothing to compare.
  if (Date.now() - lastCheck < MIN_INTERVAL_MS) return;
  lastCheck = Date.now();
  try {
    const response = await fetch("/", { cache: "no-store" });
    if (!response.ok) return;
    const latest = (await response.text()).match(ENTRY)?.[0];
    if (!latest || latest === current) return;
    // Reload once per new build; if that didn't help, don't loop.
    if (sessionStorage.getItem(RELOADED_FOR) === latest) return;
    sessionStorage.setItem(RELOADED_FOR, latest);
    window.location.reload();
  } catch (e) {
    /* offline or storage unavailable: try again next time */
  }
}

export function watchForUpdates() {
  checkForUpdate();
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") checkForUpdate();
  });
}
