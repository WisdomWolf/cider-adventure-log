// Inventory metadata shared by the inventory views. Every entry is a "bag" in
// the code and API, whatever it holds: a bag of coffee, some cans or bottles
// of a cider, or a bottle of whiskey.

import { abvToProof } from "./beverageTypes";

export const DEFAULT_DOSE_G = 16;

export const BAG_STATUSES = {
  open: { label: "Open", icon: "mdi-coffee", empty: "No open bags." },
  resting: { label: "Resting", icon: "mdi-timer-sand", empty: "Nothing resting." },
  frozen: { label: "Frozen", icon: "mdi-snowflake", empty: "Nothing in the freezer." },
  stocked: { label: "In stock", icon: "mdi-package-variant-closed", empty: "Nothing in stock." },
  ordered: { label: "On order", icon: "mdi-truck-delivery-outline", empty: "Nothing on order." },
  wishlist: { label: "Wishlist", icon: "mdi-star-outline", empty: "Wishlist is empty." },
  finished: { label: "Finished", icon: "mdi-check-circle-outline", empty: "No finished bags yet." },
  cancelled: { label: "Cancelled", icon: "mdi-close-circle-outline", empty: "" },
};

export const BAG_STATUS_OPTIONS = Object.entries(BAG_STATUSES).map(([value, { label }]) => ({
  value,
  title: label,
}));

// How each beverage type's inventory works and what things are called.
export const INVENTORY_TYPES = {
  coffee: {
    icon: "mdi-coffee-outline",
    mine: "My bags",
    all: "All coffees",
    beverage: "coffee",
    maker: "Roaster",
    add: "Add bag",
    addTitle: "Add a Bag",
    editTitle: "Edit Bag",
    // Headings on the edit form: this entry, and what belongs to the beverage.
    thisOne: "This bag",
    beverageFields: "Name, photo, origin, tasting notes…",
    deleteTitle: "Delete bag?",
    heading: "Bags",
    empty: "No bags yet. Add one to your wishlist or log a bag you already have.",
    // Sections, in the order they appear.
    activeStatuses: ["open", "resting", "frozen", "ordered", "wishlist"],
    // Must mirror BAG_TRANSITIONS in api/models.py.
    transitions: {
      wishlist: ["ordered", "resting", "frozen", "open", "cancelled"],
      ordered: ["resting", "frozen", "open", "cancelled", "wishlist"],
      resting: ["frozen", "open", "finished"],
      frozen: ["resting", "open", "finished"],
      open: ["frozen", "finished"],
      finished: ["open"],
      cancelled: ["wishlist"],
    },
    // The one-tap "next step" for each status; others live in the menu.
    primary: {
      wishlist: "ordered",
      ordered: "resting",
      resting: "open",
      frozen: "open",
      finished: "open",
      cancelled: "wishlist",
    },
    dates: ["ordered_at", "received_at", "frozen_at", "thawed_at", "opened_at", "finished_at"],
    statuses: {},
  },
  cider: {
    icon: "mdi-glass-mug-variant",
    mine: "My cider",
    all: "All ciders",
    beverage: "cider",
    maker: "Cidery",
    add: "Add cider",
    addTitle: "Add Cider",
    editTitle: "Edit Cider Stock",
    // Headings on the edit form: this entry, and what belongs to the beverage.
    thisOne: "This stock",
    beverageFields: "Name, photo, ABV, style…",
    deleteTitle: "Delete from your stock?",
    heading: "In stock & wishlist",
    empty: "No cider yet. Add one to your wishlist or log what you already have.",
    // "fridge" isn't a status: it's the part of an entry in stock that's cold
    // (see inSection). Nothing new goes on order; the status stays only for
    // entries that already had it.
    activeStatuses: ["fridge", "stocked", "ordered", "wishlist"],
    startStatuses: ["stocked", "wishlist"],
    transitions: {
      wishlist: ["stocked", "cancelled"],
      ordered: ["stocked", "cancelled", "wishlist"],
      stocked: ["finished"],
      finished: ["stocked"],
      cancelled: ["wishlist"],
    },
    // In stock, the main action is "Add to fridge", then "Drink one".
    primary: { wishlist: "stocked", ordered: "stocked", finished: "stocked", cancelled: "wishlist" },
    dates: ["received_at", "finished_at"],
    dateLabels: { received_at: "Purchased" },
    sizes: [355, 473, 500, 750],
    statuses: { fridge: { label: "In the fridge", icon: "mdi-fridge-outline" } },
  },
  whiskey: {
    icon: "mdi-bottle-wine-outline",
    mine: "My bottles",
    all: "All whiskeys",
    beverage: "whiskey",
    maker: "Distillery",
    add: "Add bottle",
    addTitle: "Add a Bottle",
    editTitle: "Edit Bottle",
    // Headings on the edit form: this entry, and what belongs to the beverage.
    thisOne: "This bottle",
    beverageFields: "Name, photo, proof, origin, style…",
    deleteTitle: "Delete bottle?",
    heading: "Bottles",
    empty: "No bottles yet. Add one to your wishlist or log a bottle you already have.",
    // Liquor is bought in a store, not ordered, so nothing new goes on order;
    // the status stays only for bottles that already had it.
    activeStatuses: ["open", "stocked", "ordered", "wishlist"],
    startStatuses: ["open", "stocked", "wishlist"],
    transitions: {
      wishlist: ["stocked", "open", "cancelled"],
      ordered: ["stocked", "open", "cancelled", "wishlist"],
      stocked: ["open", "finished"],
      open: ["finished"],
      finished: ["open"],
      cancelled: ["wishlist"],
    },
    // Once open, the main action is setting the level instead.
    primary: { wishlist: "stocked", ordered: "stocked", stocked: "open", finished: "open", cancelled: "wishlist" },
    dates: ["received_at", "opened_at", "finished_at"],
    dateLabels: { received_at: "Purchased" },
    sizes: [375, 700, 750, 1000],
    statuses: {
      open: { icon: "mdi-glass-tulip" },
      stocked: { label: "Unopened", icon: "mdi-bottle-wine-outline" },
    },
  },
};

// Label and icon for a status, in this beverage type's terms.
export function statusInfo(status, type = "coffee") {
  return { ...BAG_STATUSES[status], ...INVENTORY_TYPES[type]?.statuses[status] };
}

// Whether an entry belongs in a section of the inventory. Cider in stock can be
// in two: the cans or bottles in the fridge, and the rest.
export function inSection(bag, section) {
  if (bag.beverage_type !== "cider" || bag.status !== "stocked") return bag.status === section;
  if (section === "fridge") return bag.quantity_cold > 0;
  return section === "stocked" && bag.quantity_left > bag.quantity_cold;
}

// Rough whiskey fill levels, as offered on an open bottle.
export const FILL_LEVELS = [
  { pct: 100, label: "Full" },
  { pct: 75, label: "¾ full" },
  { pct: 50, label: "Half full" },
  { pct: 25, label: "¼ full" },
];

export function fillLabel(pct) {
  return FILL_LEVELS.reduce((best, l) => (Math.abs(l.pct - pct) < Math.abs(best.pct - pct) ? l : best)).label;
}

// Can and bottle sizes the way they're usually written.
export function formatSize(ml) {
  if (!ml) return "";
  const named = { 355: "12 oz", 473: "16 oz", 1000: "1 L" };
  return named[ml] || `${Math.round(ml)} ml`;
}

// "4 × 16 oz", "750 ml", "4 ×" with whatever is known.
export function packLabel(bag) {
  const size = formatSize(bag.size_ml);
  if (bag.quantity > 1) return size ? `${bag.quantity} × ${size}` : `${bag.quantity} of them`;
  return size;
}

// What sets a bottle of whiskey apart: "2023 · Batch C923 · 133 proof".
export function releaseLabel(bag) {
  const batch = bag.batch_number || "";
  return [bag.year, batch && (/^(batch|barrel|lot)\b/i.test(batch) ? batch : `Batch ${batch}`), bag.abv && `${abvToProof(bag.abv)} proof`].filter(Boolean).join(" · ");
}

// "Genure", "Genure and Ben", "Genure, Ben and Sam".
export function nameList(people) {
  const names = people.map((p) => p.name);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] || "";
}

export function sharingLabel(bag) {
  if (!bag.is_mine) return `From ${bag.owner?.name}`;
  return bag.shared_with.length ? `Shared with ${nameList(bag.shared_with)}` : "";
}

// Wording for a transition button, given where the bag is now.
export function transitionLabel(from, to, type = "coffee", action = null) {
  if (action === "chill") return "Add to fridge";
  if (action === "unchill") return "Take out of fridge";
  if (type !== "coffee" && from === "wishlist" && to === "stocked") return "Purchased";
  if (from === "frozen" && to === "open") return "Thaw & open";
  if (from === "frozen" && to === "resting") return "Thaw to rest";
  if (from === "finished" && to === "open") return "Reopen";
  if (from === "finished" && to === "stocked") return "Back in stock";
  if (from === "stocked" && to === "stocked") return "Drink";
  if (to === "stocked") return "Received";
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
