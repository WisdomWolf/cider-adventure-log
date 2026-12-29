// Single source of truth for per-type fields, driving both the beverage
// add/edit form (detailFields) and the add-rating dialog (ratingAttributeFields,
// which get bundled into Rating.attributes). Add a field here to start
// tracking it — no backend changes needed for ratingAttributeFields since
// they're stored as JSON. Coffee roast date lives on the bag (see
// inventory.js), not on each cup.

export const BEVERAGE_TYPES = {
  cider: {
    label: "Cider",
    detailFields: [
      { key: "abv", label: "ABV (%)", type: "number" },
      { key: "style", label: "Style", type: "text" },
    ],
    ratingAttributeFields: [],
  },
  whiskey: {
    label: "Whiskey",
    detailFields: [
      // Entered and shown as proof, the way bottles are labelled; stored as ABV.
      { key: "proof", label: "Proof", type: "number", stored: "abv", factor: 2, note: (abv) => `${abv}% ABV` },
      { key: "style", label: "Style", type: "text" },
      { key: "year", label: "Year", type: "number" },
      { key: "batch_number", label: "Batch Number", type: "text" },
    ],
    ratingAttributeFields: [],
  },
  coffee: {
    label: "Coffee",
    detailFields: [
      { key: "origin", label: "Origin", type: "text" },
      { key: "roast_level", label: "Roast Level", type: "text" },
      { key: "process", label: "Process", type: "text" },
      { key: "varietal", label: "Varietal", type: "text" },
      { key: "tasting_notes", label: "Tasting Notes", type: "textarea" },
    ],
    ratingAttributeFields: [
      { key: "grind_size", label: "Grind Size", type: "text" },
      { key: "brew_method", label: "Brew Method", type: "text" },
      { key: "water_ratio", label: "Water Ratio", type: "text" },
      { key: "water_temp_c", label: "Water Temp (°C)", type: "number" },
    ],
  },
};

export const BEVERAGE_TYPE_OPTIONS = Object.entries(BEVERAGE_TYPES).map(
  ([value, { label }]) => ({ value, title: label })
);

const isBlank = (value) => value === null || value === undefined || value === "";
const round = (n) => Math.round(n * 100) / 100;

// A beverage's saved details, as the form edits them (e.g. ABV as proof).
export function detailsToForm(type, details) {
  const form = { ...(details || {}) };
  for (const { key, stored, factor } of BEVERAGE_TYPES[type]?.detailFields || []) {
    if (!stored) continue;
    if (!isBlank(form[stored])) form[key] = round(form[stored] * factor);
    delete form[stored];
  }
  return form;
}

// The reverse: what the form holds, under the names and units that are saved.
export function detailsFromForm(type, form) {
  const details = {};
  for (const { key, stored, factor } of BEVERAGE_TYPES[type]?.detailFields || []) {
    const value = form[key];
    details[stored || key] = stored && !isBlank(value) ? Number(value) / factor : value;
  }
  return details;
}

// The other unit for a converted field, e.g. "46% ABV" while entering proof.
export function detailNote(field, form) {
  return field.note && !isBlank(form[field.key]) ? field.note(round(Number(form[field.key]) / field.factor)) : "";
}

export function typeLabel(type) {
  return BEVERAGE_TYPES[type]?.label || type;
}
