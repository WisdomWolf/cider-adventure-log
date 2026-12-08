// Bag lifecycle metadata shared by the inventory views. Status order here is
// the order sections appear on the Inventory page.

export const DEFAULT_DOSE_G = 16;

export const BAG_STATUSES = {
  open: { label: "Open", icon: "mdi-coffee", empty: "No open bags." },
  resting: { label: "Resting", icon: "mdi-timer-sand", empty: "Nothing resting." },
  frozen: { label: "Frozen", icon: "mdi-snowflake", empty: "Nothing in the freezer." },
  ordered: { label: "On order", icon: "mdi-truck-delivery-outline", empty: "Nothing on order." },
  wishlist: { label: "Wishlist", icon: "mdi-star-outline", empty: "Wishlist is empty." },
  finished: { label: "Finished", icon: "mdi-check-circle-outline", empty: "No finished bags yet." },
  cancelled: { label: "Cancelled", icon: "mdi-close-circle-outline", empty: "" },
};

export const BAG_STATUS_OPTIONS = Object.entries(BAG_STATUSES).map(([value, { label }]) => ({
  value,
  title: label,
}));

// Must mirror BAG_TRANSITIONS in api/models.py.
export const BAG_TRANSITIONS = {
  wishlist: ["ordered", "resting", "frozen", "open", "cancelled"],
  ordered: ["resting", "frozen", "open", "cancelled", "wishlist"],
  resting: ["frozen", "open", "finished"],
  frozen: ["resting", "open", "finished"],
  open: ["frozen", "finished"],
  finished: ["open"],
  cancelled: ["wishlist"],
};

// Wording for a transition button, given where the bag is now.
export function transitionLabel(from, to) {
  if (from === "frozen" && to === "open") return "Thaw & open";
  if (from === "frozen" && to === "resting") return "Thaw to rest";
  if (from === "finished" && to === "open") return "Reopen";
  if (from === "cancelled" && to === "wishlist") return "Back to wishlist";
  if (to === "resting") return from === "wishlist" || from === "ordered" ? "Received" : "Rest";
  if (to === "frozen") return "Freeze";
  if (to === "open") return "Open";
  if (to === "ordered") return "Ordered";
  if (to === "finished") return "Finished";
  if (to === "cancelled") return "Cancel";
  if (to === "wishlist") return "Back to wishlist";
  return to;
}

// The one-tap "next step" for each status; other transitions live in the menu.
export const PRIMARY_TRANSITION = {
  wishlist: "ordered",
  ordered: "resting",
  resting: "open",
  frozen: "open",
  finished: "open",
  cancelled: "wishlist",
};

const pad = (n) => String(n).padStart(2, "0");

// Naive local datetime in the format <input type="datetime-local"> uses;
// the backend stores timestamps as the browser's local time.
export function nowLocalDatetime(date = new Date()) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function todayLocalDate(date = new Date()) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function parseLocalDate(isoDate) {
  const [y, m, d] = isoDate.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

// Whole days from `isoDate` until today (positive = in the past).
export function daysSince(isoDate) {
  if (!isoDate) return null;
  const today = parseLocalDate(todayLocalDate());
  return Math.round((today - parseLocalDate(isoDate)) / 86400000);
}

export function daysBetween(fromIso, toIso) {
  if (!fromIso || !toIso) return null;
  return Math.round((parseLocalDate(toIso.slice(0, 10)) - parseLocalDate(fromIso.slice(0, 10))) / 86400000);
}

export function formatShortDate(iso) {
  if (!iso) return "";
  const date = iso.length <= 10 ? parseLocalDate(iso) : new Date(iso);
  const sameYear = date.getFullYear() === new Date().getFullYear();
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", ...(sameYear ? {} : { year: "numeric" }) });
}

export function formatGrams(grams) {
  if (grams === null || grams === undefined) return "";
  return `${Math.round(grams * 10) / 10}g`;
}

// Common bag sizes, for quick-pick chips.
export const BAG_SIZES = [
  { label: "250g", grams: 250 },
  { label: "12 oz", grams: 340 },
  { label: "1 lb", grams: 454 },
  { label: "2 lb", grams: 907 },
];

export const REST_DAY_PRESETS = [7, 14, 21, 28];

// The active vendor discount (from Settings) that applies to a bag, matching
// the server's rule: same vendor name, or a product URL on the shop's domain.
export function matchVendorDiscount(discounts, { vendor, url }) {
  const name = (vendor || "").trim().toLowerCase();
  let host = "";
  try {
    host = url ? new URL(url).hostname.toLowerCase() : "";
  } catch (e) {
    host = "";
  }
  return (
    (discounts || []).find((d) => {
      if (!d.active) return false;
      if (name && d.vendor.trim().toLowerCase() === name) return true;
      const domain = (d.domain || "").toLowerCase();
      return Boolean(domain && host && (host === domain || host.endsWith("." + domain)));
    }) || null
  );
}
