<template>
  <v-dialog :model-value="modelValue" max-width="520px" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>Feedback</span>
        <v-btn icon size="small" variant="text" aria-label="Close" @click="close">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-tabs v-model="tab" color="primary" density="compact" class="px-4">
        <v-tab value="send">Send</v-tab>
        <v-tab value="mine">Sent{{ mine.length ? ` (${mine.length})` : "" }}</v-tab>
      </v-tabs>

      <v-card-text style="min-height: 320px;">
        <v-window v-model="tab">
          <v-window-item value="send">
            <p class="text-body-2 mb-3">Found a bug or have an idea? It goes straight to the people who build Cask &amp; Cup.</p>
            <v-btn-toggle v-model="kind" mandatory color="primary" variant="outlined" density="comfortable" divided class="mb-4">
              <v-btn value="bug" prepend-icon="mdi-bug-outline">Bug</v-btn>
              <v-btn value="idea" prepend-icon="mdi-lightbulb-outline">Idea</v-btn>
              <v-btn value="other" prepend-icon="mdi-message-outline">Other</v-btn>
            </v-btn-toggle>
            <v-textarea
              v-model="message"
              :label="kind === 'bug' ? 'What happened, and what did you expect?' : kind === 'idea' ? 'What would you like to see?' : 'Your feedback'"
              rows="5"
              auto-grow
              counter="5000"
              maxlength="5000"
            ></v-textarea>

            <div class="d-flex flex-wrap ga-2 mb-2">
              <div v-for="(shot, i) in shots" :key="shot.url" class="shot-thumb">
                <img :src="shot.url" alt="Screenshot to attach" />
                <v-btn
                  icon
                  size="x-small"
                  color="surface"
                  class="shot-remove"
                  :aria-label="`Remove screenshot ${i + 1}`"
                  @click="removeShot(i)"
                ><v-icon size="16">mdi-close</v-icon></v-btn>
              </div>
            </div>
            <v-btn
              v-if="shots.length < maxShots"
              variant="tonal"
              size="small"
              prepend-icon="mdi-image-plus"
              :loading="preparing"
              @click="$refs.fileInput.click()"
            >Attach screenshot{{ shots.length ? "" : "s" }}</v-btn>
            <span class="text-caption text-medium-emphasis ml-2">Up to {{ maxShots }}</span>
            <input ref="fileInput" type="file" accept="image/*" multiple hidden @change="onFiles" />

            <p class="text-caption text-medium-emphasis mt-4">
              Sent along with it: the page you're on, the app version, and your browser and screen size.
            </p>
            <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-2">{{ error }}</v-alert>
          </v-window-item>

          <v-window-item value="mine">
            <div v-if="!mine.length" class="text-center text-medium-emphasis py-8">Nothing sent yet.</div>
            <v-card v-for="item in mine" :key="item.id" variant="outlined" class="pa-3 mb-2">
              <div class="d-flex align-center ga-2 mb-1">
                <v-chip size="x-small" variant="tonal" :prepend-icon="KINDS[item.kind].icon">{{ KINDS[item.kind].label }}</v-chip>
                <v-chip size="x-small" :color="STATUSES[item.status].color" variant="flat">{{ STATUSES[item.status].label }}</v-chip>
                <v-spacer></v-spacer>
                <span class="text-caption text-medium-emphasis">{{ formatShortDate(item.created_at) }}</span>
              </div>
              <div class="text-body-2 message">{{ item.message }}</div>
              <div v-if="item.attachment_ids.length" class="d-flex ga-2 mt-2">
                <a v-for="id in item.attachment_ids" :key="id" :href="`/api/feedback/attachments/${id}`" target="_blank" rel="noopener">
                  <img :src="`/api/feedback/attachments/${id}`" class="sent-thumb rounded" alt="Attached screenshot" />
                </a>
              </div>
            </v-card>
          </v-window-item>
        </v-window>
      </v-card-text>

      <v-card-actions v-if="tab === 'send'">
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="close">Cancel</v-btn>
        <v-btn color="primary" variant="flat" :loading="sending" :disabled="!message.trim() || preparing" @click="send">Send</v-btn>
      </v-card-actions>
    </v-card>
    <v-snackbar v-model="sent" :timeout="4000" color="primary">Thanks, your feedback was sent.</v-snackbar>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { formatShortDate } from "../inventory";
import { FEEDBACK_KINDS as KINDS, FEEDBACK_STATUSES as STATUSES, feedbackContext } from "../feedback";

const MAX_SIDE = 2000;

// Shrink a picked image in the browser before upload (phone screenshots can
// be several MB). Re-drawing also drops the photo's EXIF data.
async function shrink(file) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    return blob || file;
  } catch (e) {
    return file; // Let the server decode it (or say it can't).
  }
}

export default {
  props: {
    modelValue: { type: Boolean, default: false },
    // Where the user is in the app, e.g. "Coffee › My bags".
    view: { type: String, default: "" },
  },
  emits: ["update:modelValue"],
  data() {
    return {
      KINDS,
      STATUSES,
      tab: "send",
      kind: "bug",
      message: "",
      shots: [],
      maxShots: 3,
      preparing: false,
      sending: false,
      sent: false,
      error: "",
      mine: [],
    };
  },
  watch: {
    modelValue(open) {
      if (open) {
        this.error = "";
        this.loadMine();
      }
    },
  },
  methods: {
    formatShortDate,
    close() {
      this.$emit("update:modelValue", false);
    },
    async loadMine() {
      try {
        const { data } = await axios.get("/api/feedback/mine");
        this.mine = data;
      } catch (e) {
        this.mine = [];
      }
    },
    async onFiles(event) {
      const files = [...(event.target.files || [])].slice(0, this.maxShots - this.shots.length);
      event.target.value = "";
      this.preparing = true;
      try {
        for (const file of files) {
          const blob = await shrink(file);
          this.shots.push({ blob, url: URL.createObjectURL(blob) });
        }
      } finally {
        this.preparing = false;
      }
    },
    removeShot(i) {
      URL.revokeObjectURL(this.shots[i].url);
      this.shots.splice(i, 1);
    },
    async send() {
      this.sending = true;
      this.error = "";
      try {
        const form = new FormData();
        form.append("kind", this.kind);
        form.append("message", this.message.trim());
        form.append("context", JSON.stringify(feedbackContext(this.view, this.$vuetify.theme.global.name)));
        this.shots.forEach((shot, i) => form.append("screenshots", shot.blob, `screenshot-${i + 1}.jpg`));
        await axios.post("/api/feedback", form);
        this.shots.forEach((shot) => URL.revokeObjectURL(shot.url));
        this.shots = [];
        this.message = "";
        this.kind = "bug";
        this.sent = true;
        await this.loadMine();
        this.tab = "mine";
      } catch (error) {
        this.error = error.response?.data?.message || "Couldn't send that. Please try again.";
      } finally {
        this.sending = false;
      }
    },
  },
};
</script>

<style scoped>
.shot-thumb {
  position: relative;
  width: 84px;
  height: 84px;
}
.shot-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}
.shot-remove {
  position: absolute;
  top: -8px;
  right: -8px;
}
.sent-thumb {
  width: 56px;
  height: 56px;
  object-fit: cover;
}
.message {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
