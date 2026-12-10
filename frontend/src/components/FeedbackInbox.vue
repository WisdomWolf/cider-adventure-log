<template>
  <v-dialog :model-value="modelValue" max-width="640px" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>Feedback inbox</span>
        <v-btn icon size="small" variant="text" aria-label="Close" @click="$emit('update:modelValue', false)">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <div class="px-4 pb-2">
        <v-chip-group v-model="filter" mandatory selected-class="text-primary">
          <v-chip value="open" size="small" variant="outlined" filter>Open{{ counts.open ? ` (${counts.open})` : "" }}</v-chip>
          <v-chip v-for="(s, key) in STATUSES" :key="key" :value="key" size="small" variant="outlined" filter>
            {{ s.label }}{{ counts[key] ? ` (${counts[key]})` : "" }}
          </v-chip>
          <v-chip value="all" size="small" variant="outlined" filter>All</v-chip>
        </v-chip-group>
      </div>

      <v-card-text style="min-height: 320px;">
        <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-2"></v-progress-linear>
        <div v-if="!loading && !visible.length" class="text-center text-medium-emphasis py-8">Nothing here.</div>
        <v-card v-for="item in visible" :key="item.id" variant="outlined" class="pa-3 mb-3">
          <div class="d-flex align-center flex-wrap ga-2 mb-1">
            <v-chip size="x-small" variant="tonal" :prepend-icon="KINDS[item.kind].icon">{{ KINDS[item.kind].label }}</v-chip>
            <span class="text-body-2 font-weight-bold">{{ item.sender }}</span>
            <v-spacer></v-spacer>
            <span class="text-caption text-medium-emphasis">#{{ item.id }} · {{ formatShortDate(item.created_at) }}</span>
          </div>
          <div class="text-body-2 message my-2">{{ item.message }}</div>
          <div v-if="item.attachment_ids.length" class="d-flex flex-wrap ga-2 mb-2">
            <a v-for="id in item.attachment_ids" :key="id" :href="`/api/feedback/attachments/${id}`" target="_blank" rel="noopener">
              <img :src="`/api/feedback/attachments/${id}`" class="shot rounded" alt="Attached screenshot" />
            </a>
          </div>
          <div class="text-caption text-medium-emphasis font-mono context">
            <div v-if="item.context.view || item.context.page">{{ item.context.view || "" }} {{ item.context.page ? `(${item.context.page})` : "" }}</div>
            <div v-if="item.context.build">Build {{ formatBuild(item.context.build) }}</div>
            <div v-if="item.context.viewport">{{ item.context.viewport }} · {{ item.context.screen }} · {{ item.context.theme }}</div>
            <div v-if="item.context.user_agent" class="text-truncate" :title="item.context.user_agent">{{ item.context.user_agent }}</div>
          </div>
          <div class="d-flex align-center flex-wrap ga-2 mt-3">
            <v-select
              :model-value="item.status"
              :items="statusOptions"
              label="Status"
              density="compact"
              variant="outlined"
              hide-details
              style="max-width: 160px;"
              @update:model-value="setStatus(item, $event)"
            ></v-select>
            <v-spacer></v-spacer>
            <v-btn
              icon
              size="small"
              variant="text"
              :href="githubUrl(item)"
              target="_blank"
              rel="noopener"
              title="Open a new GitHub issue with this feedback (without who sent it)"
              aria-label="Open as GitHub issue"
            ><v-icon>mdi-github</v-icon></v-btn>
            <v-btn icon size="small" variant="text" title="Copy as a GitHub issue" aria-label="Copy as GitHub issue" @click="copy(item)">
              <v-icon>mdi-content-copy</v-icon>
            </v-btn>
          </div>
        </v-card>
      </v-card-text>
    </v-card>
    <v-snackbar v-model="snack.show" :timeout="3000" :color="snack.error ? 'error' : 'primary'">{{ snack.text }}</v-snackbar>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { formatShortDate } from "../inventory";
import { FEEDBACK_KINDS as KINDS, FEEDBACK_STATUSES as STATUSES, githubIssueText, GITHUB_NEW_ISSUE_URL } from "../feedback";

export default {
  props: {
    modelValue: { type: Boolean, default: false },
  },
  emits: ["update:modelValue", "changed"],
  data() {
    return {
      KINDS,
      STATUSES,
      statusOptions: Object.entries(STATUSES).map(([value, s]) => ({ value, title: s.label })),
      items: [],
      loading: false,
      filter: "open",
      snack: { show: false, text: "", error: false },
    };
  },
  computed: {
    counts() {
      const counts = { open: 0 };
      for (const item of this.items) {
        counts[item.status] = (counts[item.status] || 0) + 1;
        if (item.status === "new" || item.status === "planned") counts.open += 1;
      }
      return counts;
    },
    visible() {
      if (this.filter === "all") return this.items;
      if (this.filter === "open") return this.items.filter((i) => i.status === "new" || i.status === "planned");
      return this.items.filter((i) => i.status === this.filter);
    },
  },
  watch: {
    modelValue(open) {
      if (open) this.load();
    },
  },
  methods: {
    formatShortDate,
    formatBuild(iso) {
      const date = new Date(iso);
      return isNaN(date) ? iso : date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    },
    async load() {
      this.loading = true;
      try {
        const { data } = await axios.get("/api/feedback");
        this.items = data;
      } catch (error) {
        this.snack = { show: true, text: error.response?.data?.message || "Couldn't load feedback.", error: true };
      } finally {
        this.loading = false;
      }
    },
    async setStatus(item, status) {
      const previous = item.status;
      item.status = status;
      try {
        await axios.put(`/api/feedback/${item.id}`, { status });
        this.$emit("changed");
      } catch (error) {
        item.status = previous;
        this.snack = { show: true, text: error.response?.data?.message || "Couldn't update that.", error: true };
      }
    },
    githubUrl(item) {
      const { title, body } = githubIssueText(item);
      return `${GITHUB_NEW_ISSUE_URL}?${new URLSearchParams({ title, body })}`;
    },
    async copy(item) {
      const { title, body } = githubIssueText(item);
      try {
        await navigator.clipboard.writeText(`${title}\n\n${body}`);
        this.snack = { show: true, text: "Copied as a GitHub issue.", error: false };
      } catch (e) {
        this.snack = { show: true, text: "Couldn't copy to the clipboard.", error: true };
      }
    },
  },
};
</script>

<style scoped>
.message {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.shot {
  width: 96px;
  height: 96px;
  object-fit: cover;
  border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}
.context {
  overflow-wrap: anywhere;
}
</style>
