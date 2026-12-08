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
        <slot name="prepend" :form="form" :apply="applyPrefill"></slot>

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
          <v-autocomplete
            v-if="coffeeMode === 'existing'"
            v-model="form.beverage_id"
            :items="coffeeItems"
            label="Coffee"
            :rules="[required]"
            auto-select-first
          ></v-autocomplete>
          <template v-else>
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

        <v-combobox v-model="form.vendor" :items="vendors" label="Bought from" clearable></v-combobox>
        <v-text-field v-model="form.url" label="Product URL" type="url" clearable></v-text-field>

        <div class="d-flex ga-3">
          <v-text-field v-model="form.price" label="Price ($)" type="number" step="0.01" min="0"></v-text-field>
          <v-text-field v-model="form.weight_g" label="Weight (g)" type="number" min="0"></v-text-field>
        </div>
        <div class="d-flex flex-wrap ga-1 mt-n3 mb-4">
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
          <v-text-field v-model="form.rest_days" label="Rest (days)" type="number" min="0"></v-text-field>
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

        <v-textarea v-model="form.notes" label="Notes" rows="2" auto-grow clearable></v-textarea>

        <v-expansion-panels v-if="isEdit" variant="accordion" class="mb-2">
          <v-expansion-panel title="Dates">
            <v-expansion-panel-text>
              <v-text-field
                v-for="field in timestampFields"
                :key="field.key"
                v-model="form[field.key]"
                :label="field.label"
                type="datetime-local"
                clearable
              ></v-text-field>
            </v-expansion-panel-text>
          </v-expansion-panel>
        </v-expansion-panels>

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
import { BAG_SIZES, BAG_STATUSES, REST_DAY_PRESETS } from "../inventory";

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
    weight_g: "",
    roast_date: "",
    rest_days: "",
    notes: "",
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
    // Values to start the form with (e.g. scraped from a product URL).
    prefill: { type: Object, default: null },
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
  },
  watch: {
    modelValue(open) {
      if (open) this.reset();
    },
  },
  methods: {
    required(v) {
      return (v !== null && v !== undefined && String(v).trim() !== "") || "Required";
    },
    beverageTitle(b) {
      return b ? `${b.brand} — ${b.name}` : "";
    },
    reset() {
      this.error = "";
      this.saving = false;
      this.createdBeverageId = null;
      this.form = emptyForm();
      this.coffeeMode = this.coffees.length ? "existing" : "new";
      if (this.bag) {
        for (const key of ["vendor", "url", "price", "weight_g", "roast_date", "rest_days", "notes"]) {
          this.form[key] = this.bag[key] ?? "";
        }
        for (const { key } of TIMESTAMP_FIELDS) {
          this.form[key] = this.bag[key] ? this.bag[key].slice(0, 16) : "";
        }
      }
      if (this.prefill) this.applyPrefill(this.prefill);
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
      if (this.form.newImageUrl) data.append("image_url", this.form.newImageUrl);
      const { data: created } = await axios.post("/api/beverages", data, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      return created.id;
    },
    bagPayload() {
      const payload = {};
      for (const key of ["vendor", "url", "price", "weight_g", "roast_date", "rest_days", "notes"]) {
        payload[key] = this.form[key] === "" ? null : this.form[key];
      }
      if (this.isEdit) {
        for (const { key } of TIMESTAMP_FIELDS) {
          payload[key] = this.form[key] || null;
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
        this.$emit("saved", saved);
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
