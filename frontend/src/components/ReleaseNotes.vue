<template>
  <v-dialog :model-value="modelValue" max-width="520px" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>What's new</span>
        <v-btn icon size="small" variant="text" aria-label="Close" @click="$emit('update:modelValue', false)">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-card-subtitle class="font-mono">Built {{ buildDate }}</v-card-subtitle>
      <v-card-text>
        <section v-for="release in notes" :key="release.date" class="mb-4">
          <h3 class="text-subtitle-2 font-weight-bold mb-1">{{ formatDate(release.date) }}</h3>
          <ul class="text-body-2 notes">
            <li v-for="(item, i) in release.items" :key="i">{{ item }}</li>
          </ul>
        </section>
      </v-card-text>
    </v-card>
  </v-dialog>
</template>

<script>
import { RELEASE_NOTES } from "../releaseNotes";

export default {
  props: {
    modelValue: { type: Boolean, default: false },
    buildDate: { type: String, default: "" },
  },
  emits: ["update:modelValue"],
  data() {
    return { notes: RELEASE_NOTES };
  },
  methods: {
    formatDate(iso) {
      const [y, m, d] = iso.split("-").map(Number);
      return new Date(y, m - 1, d).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });
    },
  },
};
</script>

<style scoped>
.notes {
  padding-left: 1.25rem;
}
.notes li {
  margin-bottom: 0.25rem;
}
</style>
