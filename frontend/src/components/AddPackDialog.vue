<template>
  <v-dialog :model-value="modelValue" max-width="560px" persistent scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="font-display text-h6 font-weight-bold">Add a Variety Pack</v-card-title>
      <v-card-text>
        <v-text-field v-model="form.name" label="Pack name" placeholder="Mad Chill Variety Pack"></v-text-field>
        <v-combobox v-model="form.brand" :items="brands" label="Cidery"></v-combobox>
        <v-select v-model="form.status" :items="statuses" label="Where is it now?"></v-select>
        <div class="d-flex ga-3">
          <v-text-field v-model="form.price" label="Pack price ($)" type="number" step="0.01" min="0" style="flex: 1;"></v-text-field>
          <v-select v-model="form.size_ml" :items="sizes" label="Size of each" style="flex: 1;"></v-select>
        </div>
        <v-text-field v-model="form.url" label="Product URL" type="url" clearable></v-text-field>

        <div class="font-display font-weight-bold mb-1">Flavors</div>
        <div class="text-caption text-medium-emphasis mb-3">Pick ones you've had before, or type a new name.</div>
        <div v-for="(flavor, i) in form.flavors" :key="flavor.key" class="mb-3">
          <div class="d-flex align-start ga-2">
            <v-combobox v-model="flavor.cider" :items="ciderItems" :label="`Flavor ${i + 1}`" hide-details @update:model-value="onFlavor(flavor)"></v-combobox>
            <v-text-field v-model="flavor.quantity" label="Count" type="number" min="1" step="1" hide-details class="flex-grow-0" style="width: 80px;"></v-text-field>
            <v-btn icon size="small" variant="text" class="mt-1" :disabled="form.flavors.length === 1" :aria-label="`Remove flavor ${i + 1}`" @click="form.flavors.splice(i, 1)">
              <v-icon>mdi-minus-circle-outline</v-icon>
            </v-btn>
          </div>
          <v-checkbox v-model="flavor.exclusive" label="Only sold in this pack" density="compact" color="primary" hide-details></v-checkbox>
        </div>
        <v-btn variant="tonal" size="small" prepend-icon="mdi-plus" @click="addFlavor">Add flavor</v-btn>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-4">{{ error }}</v-alert>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="$emit('update:modelValue', false)">Cancel</v-btn>
        <v-btn color="primary" variant="flat" :loading="saving" @click="save">Add pack</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { INVENTORY_TYPES, formatSize, nowLocalDatetime, statusInfo } from "../inventory";

const { sizes, startStatuses } = INVENTORY_TYPES.cider;
let nextKey = 0;
const emptyFlavor = (quantity) => ({ key: nextKey++, cider: null, quantity, exclusive: false });

// Adds a variety pack of cider with all its flavors at once.
export default {
  props: {
    modelValue: { type: Boolean, default: false },
    // Ciders already in the catalog.
    beverages: { type: Array, default: () => [] },
  },
  emits: ["update:modelValue", "saved"],
  data() {
    return {
      form: this.emptyForm(),
      saving: false,
      error: "",
      sizes: sizes.map((ml) => ({ value: ml, title: formatSize(ml) })),
      statuses: [...startStatuses].reverse().map((value) => ({ value, title: statusInfo(value, "cider").label })),
    };
  },
  computed: {
    brands() {
      return [...new Set(this.beverages.map((b) => b.brand))].sort();
    },
    // Once a cidery is chosen, only its ciders.
    ciderItems() {
      const brand = (this.form.brand || "").trim().toLowerCase();
      const own = this.beverages.filter((b) => b.brand.toLowerCase() === brand);
      return (own.length ? own : this.beverages)
        .map((b) => ({ value: b.id, title: own.length ? b.name : `${b.brand} — ${b.name}`, soldIn: b.details?.sold_in }))
        .sort((a, b) => a.title.localeCompare(b.title));
    },
  },
  watch: {
    modelValue(open) {
      if (!open) return;
      this.form = this.emptyForm();
      this.error = "";
    },
  },
  methods: {
    emptyForm() {
      return { name: "", brand: "", status: "wishlist", price: "", size_ml: 355, url: "", flavors: [emptyFlavor(3), emptyFlavor(3)] };
    },
    addFlavor() {
      this.form.flavors.push(emptyFlavor(this.form.flavors[this.form.flavors.length - 1].quantity));
    },
    // Keeps what's already noted on a cider that's been in this pack before.
    onFlavor(flavor) {
      if (flavor.cider?.soldIn?.includes((this.form.name || "").trim())) flavor.exclusive = true;
    },
    async save() {
      const { name, brand, status, price, size_ml, url } = this.form;
      const flavors = this.form.flavors
        .filter((f) => (typeof f.cider === "string" ? f.cider.trim() : f.cider))
        .map(({ cider, quantity, exclusive }) => ({
          ...(typeof cider === "string" ? { name: cider } : { beverage_id: cider.value }),
          quantity,
          exclusive,
        }));
      this.error = "";
      this.saving = true;
      try {
        await axios.post("/api/packs", { name, brand, status, price: price === "" ? null : price, size_ml, url, flavors, at: nowLocalDatetime() });
        this.$emit("saved", `Added ${name.trim()}`);
        this.$emit("update:modelValue", false);
      } catch (error) {
        this.error = error.response?.data?.message || error.message;
      } finally {
        this.saving = false;
      }
    },
  },
};
</script>
