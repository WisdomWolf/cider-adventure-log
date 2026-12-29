<template>
  <v-dialog :model-value="modelValue" max-width="600px" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="font-display text-h6 font-weight-bold">Edit {{ beverage ? typeLabel(beverage.type) : "" }}</v-card-title>
      <v-card-text>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mb-3">{{ error }}</v-alert>
        <v-progress-linear v-if="loading" indeterminate color="primary"></v-progress-linear>
        <template v-if="beverage">
          <p class="text-body-2 text-medium-emphasis mb-4">
            This changes the {{ beverage.type }} itself, everywhere it appears and for everyone.
          </p>
          <BeverageForm
            :beverage-brands="brands"
            :beverage-names="names"
            :initial-beverage="beverage"
            :saving="saving"
            @add-beverage="save"
          />
        </template>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="$emit('update:modelValue', false)">Cancel</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { typeLabel } from "../beverageTypes";
import BeverageForm from "./BeverageForm.vue";

// Edits the beverage itself (name, photo, details), as opposed to one bag or
// bottle of it (BagFormDialog).
export default {
  components: { BeverageForm },
  props: {
    modelValue: { type: Boolean, default: false },
    beverageId: { type: Number, default: null },
    brands: { type: Array, default: () => [] },
    names: { type: Array, default: () => [] },
  },
  emits: ["update:modelValue", "saved"],
  data() {
    return { beverage: null, loading: false, saving: false, error: "" };
  },
  watch: {
    modelValue(open) {
      if (open) this.load();
    },
  },
  methods: {
    typeLabel,
    async load() {
      this.beverage = null;
      this.error = "";
      this.loading = true;
      try {
        ({ data: this.beverage } = await axios.get(`/api/beverages/${this.beverageId}`));
      } catch (error) {
        this.error = error.response?.data?.message || error.message;
      } finally {
        this.loading = false;
      }
    },
    async save(formData) {
      this.error = "";
      this.saving = true;
      try {
        await axios.put(`/api/beverages/${this.beverageId}`, formData, { headers: { "Content-Type": "multipart/form-data" } });
        this.$emit("saved");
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
