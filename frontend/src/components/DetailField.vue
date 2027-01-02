<template>
  <v-textarea
    v-if="field.type === 'textarea'"
    :model-value="modelValue"
    :label="field.label"
    rows="2"
    auto-grow
    clearable
    @update:model-value="$emit('update:modelValue', $event)"
  ></v-textarea>
  <!-- Suggestions, but anything can be typed -->
  <v-combobox
    v-else-if="field.options"
    :model-value="modelValue"
    :items="options"
    :label="field.label"
    :multiple="field.multiple"
    :chips="field.multiple"
    :closable-chips="field.multiple"
    clearable
    @update:model-value="$emit('update:modelValue', tidy($event))"
  ></v-combobox>
  <v-text-field
    v-else
    :model-value="modelValue"
    :label="field.label"
    :type="field.type"
    :hint="hint"
    :persistent-hint="!!hint"
    :class="{ 'mb-2': hint }"
    step="any"
    clearable
    @update:model-value="$emit('update:modelValue', $event)"
  ></v-text-field>
</template>

<script>
import axios from "@/axios";

// One of a beverage type's detailFields (see beverageTypes.js).
export default {
  props: {
    modelValue: { type: [String, Number, Array], default: null },
    field: { type: Object, required: true },
    hint: { type: String, default: "" },
  },
  emits: ["update:modelValue"],
  data() {
    return { packNames: [] };
  },
  computed: {
    options() {
      return [...this.field.options, ...this.packNames];
    },
  },
  async mounted() {
    if (!this.field.suggestPacks) return;
    try {
      const { data } = await axios.get("/api/packs");
      this.packNames = [...new Set(data.map((p) => p.name))];
    } catch (e) {
      // No suggestions; names can still be typed.
    }
  },
  methods: {
    // Typing "bourbon" means the "Bourbon" on the list.
    tidy(value) {
      const match = (text) => {
        const typed = String(text).trim();
        return this.options.find((o) => o.toLowerCase() === typed.toLowerCase()) || typed;
      };
      if (Array.isArray(value)) return [...new Set(value.map(match).filter(Boolean))];
      return value ? match(value) : value;
    },
  },
};
</script>
