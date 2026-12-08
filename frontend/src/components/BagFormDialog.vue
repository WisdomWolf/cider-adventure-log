<template>
  <v-dialog :model-value="modelValue" max-width="560px" persistent scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>{{ isEdit ? "Edit Bag" : "Add a Bag" }}</span>
        <v-btn icon size="small" variant="text" aria-label="Close" @click="close">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-card-text>
        <!-- Coffee: fixed when editing, pick existing or create new when adding -->
        <template v-if="isEdit || presetBeverage">
          <div class="mb-4">
            <div class="text-caption text-medium-emphasis">Coffee</div>
            <div class="font-weight-bold">{{ beverageTitle(isEdit ? bag.beverage : presetBeverage) }}</div>
          </div>
        </template>
        <template v-else>
          <v-btn-toggle v-model="coffeeMode" mandatory density="compact" color="primary" variant="outlined" class="mb-3">
            <v-btn value="existing" size="small">Existing coffee</v-btn>
            <v-btn value="new" size="small">New coffee</v-btn>
          </v-btn-toggle>
          <v-alert v-if="lookupNote" :type="lookupNote.type" variant="tonal" density="compact" class="mb-3">
            {{ lookupNote.text }}
          </v-alert>
          <v-autocomplete
            v-if="coffeeMode === 'existing'"
            v-model="form.beverage_id"
            :items="coffeeItems"
            label="Coffee"
            :rules="[required]"
            auto-select-first
          ></v-autocomplete>
          <template v-else>
            <!-- Fill everything in from a product page -->
            <div class="d-flex ga-2 align-start">
              <v-text-field
                v-model="lookupUrl"
                label="Product link"
                placeholder="https://…"
                prepend-inner-icon="mdi-link-variant"
                type="url"
                clearable
                :disabled="looking"
                @keyup.enter="lookup()"
              ></v-text-field>
              <v-btn
                color="primary"
                variant="tonal"
                height="48"
                :loading="looking"
                :disabled="!lookupUrl"
                @click="lookup()"
              >Look up</v-btn>
            </div>
            <v-combobox v-model="form.newBrand" :items="brands" label="Roaster" :rules="[required]"></v-combobox>
            <v-text-field v-model="form.newName" label="Coffee name" :rules="[required]"></v-text-field>
            <template v-for="field in coffeeDetailFields" :key="field.key">
              <v-textarea
                v-if="field.type === 'textarea'"
                v-model="form.newDetails[field.key]"
                :label="field.label"
                rows="2"
                auto-grow
              ></v-textarea>
              <v-text-field v-else v-model="form.newDetails[field.key]" :label="field.label"></v-text-field>
            </template>
            <v-text-field v-model="form.newImageUrl" label="Image URL (optional)" clearable></v-text-field>
            <v-textarea v-model="form.newDescription" label="Description (optional)" rows="2" auto-grow></v-textarea>
          </template>
        </template>

        <v-select
          v-if="!isEdit"
          v-model="form.status"
          :items="startStatusOptions"
          label="Where is it now?"
        ></v-select>
        <template v-if="visibleDateFields.length">
          <div class="text-caption text-medium-emphasis mb-2">
            {{ isEdit ? "When it happened" : "When it happened (leave blank for today)" }}
          </div>
          <div class="date-grid">
            <v-text-field
              v-for="field in visibleDateFields"
              :key="field.key"
              v-model="form[field.key]"
              :label="field.label"
              type="date"
              clearable
            ></v-text-field>
          </div>
        </template>
        <v-btn
          v-if="hiddenDateCount"
          variant="text"
          size="small"
          prepend-icon="mdi-calendar-plus"
          class="mt-n2 mb-2"
          @click="showAllDates = true"
        >More dates</v-btn>

        <v-combobox v-model="form.vendor" :items="vendors" label="Bought from" clearable></v-combobox>
        <v-text-field v-model="form.url" label="Product URL" type="url" clearable></v-text-field>

        <div class="d-flex ga-3">
          <v-text-field v-model="form.price" label="List price ($)" type="number" step="0.01" min="0"></v-text-field>
          <v-text-field
            v-model="form.discount_pct"
            label="% off"
            type="number"
            min="0"
            max="100"
            :placeholder="autoDiscount ? 'Auto' : '0'"
            persistent-placeholder
            class="flex-grow-0"
            style="width: 110px;"
          ></v-text-field>
        </div>
        <div v-if="discountHint" class="text-caption text-medium-emphasis mt-n3 mb-4">{{ discountHint }}</div>
        <v-text-field v-model="form.weight_g" label="Weight (g)" type="number" min="0"></v-text-field>
        <div v-if="variants.length > 1" class="mt-n3 mb-3">
          <div class="text-caption text-medium-emphasis mb-1">Sizes on the product page</div>
          <div class="d-flex flex-wrap ga-1">
            <v-chip
              v-for="(variant, i) in variants"
              :key="i"
              size="small"
              color="coffee"
              :variant="Number(form.weight_g) === variant.weight_g && Number(form.price) === variant.price ? 'flat' : 'tonal'"
              @click="chooseVariant(variant)"
            >{{ variantLabel(variant) }}</v-chip>
          </div>
        </div>
        <div v-else class="d-flex flex-wrap ga-1 mt-n3 mb-4">
          <v-chip
            v-for="size in bagSizes"
            :key="size.grams"
            size="small"
            :variant="Number(form.weight_g) === size.grams ? 'flat' : 'tonal'"
            color="coffee"
            @click="form.weight_g = size.grams"
          >{{ size.label }}</v-chip>
        </div>

        <div class="d-flex ga-3">
          <v-text-field v-model="form.roast_date" label="Roast date" type="date" clearable></v-text-field>
          <v-text-field v-model="form.rest_days" label="Rest (days)" type="number" min="0" class="flex-grow-0" style="width: 120px;"></v-text-field>
        </div>
        <div class="d-flex flex-wrap ga-1 mt-n3 mb-4">
          <v-chip
            v-for="days in restPresets"
            :key="days"
            size="small"
            :variant="Number(form.rest_days) === days ? 'flat' : 'tonal'"
            color="coffee"
            @click="form.rest_days = days"
          >{{ days }}d</v-chip>
        </div>
        <div v-if="restHint" class="text-caption text-medium-emphasis mt-n2 mb-4">{{ restHint }}</div>

        <v-textarea v-model="form.notes" label="Notes" rows="2" auto-grow clearable></v-textarea>


        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-2">{{ error }}</v-alert>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="close">Cancel</v-btn>
        <v-btn color="primary" variant="flat" :loading="saving" @click="save">{{ isEdit ? "Save" : "Add Bag" }}</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { BEVERAGE_TYPES } from "../beverageTypes";
import { BAG_SIZES, BAG_STATUSES, REST_DAY_PRESETS, matchVendorDiscount } from "../inventory";

// Dates each status implies the bag has been through (the rest — e.g. a
// frozen-then-thawed open bag — are behind "Other dates").
const STATUS_DATES = {
  wishlist: [],
  ordered: ["ordered_at"],
  resting: ["ordered_at", "received_at"],
  frozen: ["ordered_at", "received_at", "frozen_at"],
  open: ["ordered_at", "received_at", "opened_at"],
  finished: ["ordered_at", "received_at", "opened_at", "finished_at"],
  cancelled: ["ordered_at"],
};

const TIMESTAMP_FIELDS = [
  { key: "ordered_at", label: "Ordered" },
  { key: "received_at", label: "Received" },
  { key: "frozen_at", label: "Frozen" },
  { key: "thawed_at", label: "Thawed" },
  { key: "opened_at", label: "Opened" },
  { key: "finished_at", label: "Finished" },
];

function emptyForm() {
  return {
    beverage_id: null,
    newBrand: "",
    newName: "",
    newDetails: {},
    newImageUrl: "",
    newDescription: "",
    status: "wishlist",
    vendor: "",
    url: "",
    price: "",
    discount_pct: "",
    weight_g: "",
    roast_date: "",
    rest_days: "",
    notes: "",
    ...Object.fromEntries(TIMESTAMP_FIELDS.map(({ key }) => [key, ""])),
  };
}

export default {
  props: {
    modelValue: { type: Boolean, default: false },
    // Bag being edited; null to add a new one.
    bag: { type: Object, default: null },
    // Beverage to add a bag of (e.g. from the coffee's detail page).
    presetBeverage: { type: Object, default: null },
    coffees: { type: Array, default: () => [] },
    vendors: { type: Array, default: () => [] },
    // Values to start the form with.
    prefill: { type: Object, default: null },
    // Look up a product page as soon as the dialog opens: { url, page? }, where
    // `page` is product data a bookmarklet collected in the user's browser.
    autoLookup: { type: Object, default: null },
  },
  emits: ["update:modelValue", "saved"],
  data() {
    return {
      form: emptyForm(),
      coffeeMode: "existing",
      saving: false,
      error: "",
      // Set once a new coffee is created, so retrying after a failed bag save
      // doesn't create the coffee twice.
      createdBeverageId: null,
      imageWarning: false,
      lookupUrl: "",
      looking: false,
      lookupNote: null,
      variants: [],
      vendorDiscounts: [],
      showAllDates: false,
      bagSizes: BAG_SIZES,
      restPresets: REST_DAY_PRESETS,
      timestampFields: TIMESTAMP_FIELDS,
      startStatusOptions: ["wishlist", "ordered", "resting", "frozen", "open"].map((value) => ({
        value,
        title: BAG_STATUSES[value].label,
      })),
    };
  },
  computed: {
    isEdit() {
      return !!this.bag;
    },
    coffeeItems() {
      return this.coffees
        .map((c) => ({ value: c.id, title: this.beverageTitle(c) }))
        .sort((a, b) => a.title.localeCompare(b.title));
    },
    brands() {
      return [...new Set(this.coffees.map((c) => c.brand))].sort();
    },
    coffeeDetailFields() {
      return BEVERAGE_TYPES.coffee.detailFields;
    },
    currentStatus() {
      return this.isEdit ? this.bag.status : this.form.status;
    },
    visibleDateFields() {
      let implied = STATUS_DATES[this.currentStatus] || [];
      // A new bag that's already in the house rarely needs its order date.
      if (!this.isEdit && this.currentStatus !== "ordered") implied = implied.filter((key) => key !== "ordered_at");
      return TIMESTAMP_FIELDS.filter(({ key }) => {
        if (this.showAllDates || implied.includes(key)) return true;
        return Boolean(this.isEdit && this.bag[key]);
      });
    },
    hiddenDateCount() {
      if (this.currentStatus === "wishlist") return 0;
      return TIMESTAMP_FIELDS.length - this.visibleDateFields.length;
    },
    restHint() {
      const roast = this.form.roast_date;
      if (!roast) return this.form.rest_days !== "" ? "Days to rest after roasting before opening" : "";
      const day = 86400000;
      const roastMs = new Date(`${roast}T00:00`).getTime();
      const parts = [];
      const rest = Number(this.form.rest_days);
      if (this.form.rest_days !== "" && rest >= 0) {
        const ready = new Date(roastMs + rest * day);
        parts.push(`Ready to open ${ready.toLocaleDateString(undefined, { month: "short", day: "numeric" })}`);
      }
      const restedUntil = (key) => {
        const value = this.form[key];
        return value ? Math.round((new Date(`${value.slice(0, 10)}T00:00`).getTime() - roastMs) / day) : null;
      };
      const frozen = restedUntil("frozen_at");
      const opened = restedUntil("opened_at");
      if (frozen !== null) parts.push(`frozen ${frozen}d off roast`);
      if (opened !== null) parts.push(`opened ${opened}d off roast`);
      return parts.join(" · ");
    },
    autoDiscount() {
      // A bag already bought keeps whatever discount it was saved with.
      if (this.isEdit && this.bag.status !== "wishlist") return null;
      return matchVendorDiscount(this.vendorDiscounts, this.form);
    },
    discountHint() {
      const price = Number(this.form.price);
      const explicit = this.form.discount_pct !== "" && this.form.discount_pct !== null;
      const pct = explicit ? Number(this.form.discount_pct) : this.autoDiscount?.percent;
      if (!pct) return "";
      const paid = price > 0 ? ` · you pay $${(price * (1 - pct / 100)).toFixed(2)}` : "";
      if (explicit) return `${pct}% off${paid}`;
      const status = this.isEdit ? this.bag.status : this.form.status;
      const when = status === "wishlist" ? "while it's switched on in Settings" : "and is saved with this bag";
      return `${pct}% ${this.autoDiscount.vendor} discount applies automatically ${when}${paid}`;
    },
  },
  watch: {
    modelValue(open) {
      if (open) this.reset();
    },
  },
  mounted() {
    // Created already open (e.g. a bookmarklet import on page load).
    if (this.modelValue) this.reset();
  },
  methods: {
    required(v) {
      return (v !== null && v !== undefined && String(v).trim() !== "") || "Required";
    },
    beverageTitle(b) {
      return b ? `${b.brand} — ${b.name}` : "";
    },
    async loadVendorDiscounts() {
      try {
        const { data } = await axios.get("/api/vendor-discounts");
        this.vendorDiscounts = data;
      } catch (e) {
        this.vendorDiscounts = [];
      }
    },
    reset() {
      this.loadVendorDiscounts();
      this.error = "";
      this.saving = false;
      this.createdBeverageId = null;
      this.imageWarning = false;
      this.lookupUrl = "";
      this.lookupNote = null;
      this.variants = [];
      this.showAllDates = false;
      this.form = emptyForm();
      this.coffeeMode = this.coffees.length ? "existing" : "new";
      if (this.bag) {
        for (const key of ["vendor", "url", "price", "discount_pct", "weight_g", "roast_date", "rest_days", "notes"]) {
          this.form[key] = this.bag[key] ?? "";
        }
        for (const { key } of TIMESTAMP_FIELDS) {
          this.form[key] = this.bag[key] ? this.bag[key].slice(0, 10) : "";
        }
      }
      if (this.prefill) this.applyPrefill(this.prefill);
      if (this.autoLookup && !this.bag) {
        this.coffeeMode = "new";
        this.lookupUrl = this.autoLookup.url || "";
        this.lookup(this.autoLookup.page);
      }
    },
    variantLabel(variant) {
      const parts = [];
      if (variant.weight_g) parts.push(variant.title && /oz|lb|g\b|kg/i.test(variant.title) ? variant.title : `${variant.weight_g}g`);
      else if (variant.title) parts.push(variant.title);
      if (variant.price !== null && variant.price !== undefined) parts.push(`$${variant.price.toFixed(2)}`);
      return parts.join(" · ");
    },
    chooseVariant(variant) {
      if (variant.weight_g) this.form.weight_g = variant.weight_g;
      if (variant.price !== null && variant.price !== undefined) this.form.price = variant.price;
    },
    async lookup(page = null) {
      if (!this.lookupUrl && !page) return;
      this.looking = true;
      this.lookupNote = null;
      try {
        const { data } = await axios.post("/api/scrape", { url: this.lookupUrl, ...(page ? { page } : {}) });
        const bev = data.beverage || {};
        const prefill = { ...data.bag };
        if (data.match && !this.presetBeverage) {
          prefill.beverage_id = data.match.beverage_id;
        } else if (!this.presetBeverage) {
          Object.assign(prefill, {
            brand: bev.brand,
            name: bev.name,
            details: bev.details,
            image_url: bev.image_url,
            description: bev.description,
          });
        }
        this.applyPrefill(prefill);
        this.variants = data.variants || [];
        if (data.blocked) {
          this.lookupNote = { type: "warning", text: data.message };
        } else if (data.match && !this.presetBeverage) {
          this.lookupNote = { type: "info", text: `Looks like a reorder of ${data.match.brand} — ${data.match.name}.` };
        } else if (!bev.name) {
          this.lookupNote = { type: "warning", text: "Couldn't find product details on that page. Fill in what you can below." };
        } else {
          const found = Object.keys(bev.details || {}).length;
          this.lookupNote = { type: "success", text: `Found ${bev.name}${found ? ` and ${found} detail${found === 1 ? "" : "s"}` : ""}. Check everything below.` };
        }
      } catch (error) {
        this.lookupNote = { type: "error", text: error.response?.data?.message || error.message };
      } finally {
        this.looking = false;
      }
    },
    // Merge suggested values (e.g. from a scraped product page) into the form.
    applyPrefill(prefill) {
      const { beverage_id, brand, name, details, image_url, description, ...bagFields } = prefill;
      if (beverage_id) {
        this.coffeeMode = "existing";
        this.form.beverage_id = beverage_id;
      } else if (brand || name) {
        this.coffeeMode = "new";
        this.form.newBrand = brand || this.form.newBrand;
        this.form.newName = name || this.form.newName;
        this.form.newDetails = { ...this.form.newDetails, ...(details || {}) };
        this.form.newImageUrl = image_url || this.form.newImageUrl;
        this.form.newDescription = description || this.form.newDescription;
      }
      for (const [key, value] of Object.entries(bagFields)) {
        if (key in this.form && value !== null && value !== undefined && value !== "") {
          this.form[key] = value;
        }
      }
    },
    close() {
      this.$emit("update:modelValue", false);
    },
    async createCoffee() {
      const data = new FormData();
      data.append("type", "coffee");
      data.append("brand", this.form.newBrand.trim());
      data.append("name", this.form.newName.trim());
      data.append("description", this.form.newDescription || "");
      for (const [key, value] of Object.entries(this.form.newDetails)) {
        if (value !== null && value !== undefined && value !== "") data.append(key, value);
      }
      const post = (body) => axios.post("/api/beverages", body, { headers: { "Content-Type": "multipart/form-data" } });
      if (this.form.newImageUrl) {
        const withImage = new FormData();
        for (const [key, value] of data.entries()) withImage.append(key, value);
        withImage.append("image_url", this.form.newImageUrl);
        try {
          const { data: created } = await post(withImage);
          return created.id;
        } catch (error) {
          // The image host may refuse us; save the coffee without its picture.
          if (!String(error.response?.data?.message || "").startsWith("Failed to fetch image")) throw error;
          this.imageWarning = true;
        }
      }
      const { data: created } = await post(data);
      return created.id;
    },
    bagPayload() {
      const payload = {};
      for (const key of ["vendor", "url", "price", "discount_pct", "weight_g", "roast_date", "rest_days", "notes"]) {
        payload[key] = this.form[key] === "" ? null : this.form[key];
      }
      for (const { key } of TIMESTAMP_FIELDS) {
        const value = this.form[key] || null;
        const original = this.isEdit ? this.bag[key] : null;
        if (this.isEdit) {
          // Keep the original time of day unless the date itself changed.
          payload[key] = value && original && original.slice(0, 10) === value ? original : value;
        } else if (value && this.visibleDateFields.some((f) => f.key === key)) {
          payload[key] = value;
        }
      }
      return payload;
    },
    async save() {
      this.error = "";
      if (!this.isEdit && !this.presetBeverage) {
        if (this.coffeeMode === "existing" && !this.form.beverage_id) {
          this.error = "Pick a coffee, or switch to New coffee.";
          return;
        }
        if (this.coffeeMode === "new" && (!this.form.newBrand?.trim() || !this.form.newName?.trim())) {
          this.error = "A new coffee needs a roaster and a name.";
          return;
        }
      }
      this.saving = true;
      try {
        let saved;
        if (this.isEdit) {
          ({ data: saved } = await axios.put(`/api/bags/${this.bag.id}`, this.bagPayload()));
        } else {
          let beverageId = this.presetBeverage?.id || this.form.beverage_id;
          if (!this.presetBeverage && this.coffeeMode === "new") {
            this.createdBeverageId = this.createdBeverageId || (await this.createCoffee());
            beverageId = this.createdBeverageId;
          }
          ({ data: saved } = await axios.post("/api/bags", {
            beverage_id: beverageId,
            status: this.form.status,
            ...this.bagPayload(),
          }));
        }
        this.$emit("saved", saved, { imageSkipped: this.imageWarning });
        this.close();
      } catch (error) {
        this.error = error.response?.data?.message || error.message;
      } finally {
        this.saving = false;
      }
    },
  },
};
</script>

<style scoped>
.date-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  column-gap: 12px;
}
</style>
