<template>
  <v-dialog :model-value="modelValue" max-width="480px" @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>Settings</span>
        <v-btn icon size="small" variant="text" @click="$emit('update:modelValue', false)">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-card-text>
        <p class="text-overline text-medium-emphasis mb-2">Appearance</p>
        <div class="d-flex flex-column ga-2">
          <v-card
            v-for="option in THEME_FAMILIES"
            :key="option.key"
            :variant="currentFamily === option.key ? 'tonal' : 'outlined'"
            :color="currentFamily === option.key ? 'primary' : undefined"
            class="pa-3 d-flex align-center clickable-row"
            @click="selectFamily(option.key)"
          >
            <span class="theme-swatch mr-3" :style="{ background: option.swatch }"></span>
            <div class="flex-grow-1">
              <div class="font-weight-bold">{{ option.label }}</div>
              <div class="text-caption text-medium-emphasis">{{ option.tagline }}</div>
            </div>
            <v-icon v-if="currentFamily === option.key" color="primary">mdi-check-circle</v-icon>
          </v-card>
        </div>

        <p class="text-overline text-medium-emphasis mt-6 mb-1">Add coffee from a roaster's site</p>
        <p class="text-body-2 mb-3">
          Pasting a product link into <strong>Add bag</strong> works for most roasters. For sites that block it,
          run this from the product page itself and it opens here with the details filled in.
        </p>

        <v-expansion-panels variant="accordion">
          <v-expansion-panel>
            <v-expansion-panel-title>
              <v-icon size="small" class="mr-2">mdi-apple-ios</v-icon>iPhone Shortcut (Safari)
            </v-expansion-panel-title>
            <v-expansion-panel-text class="text-body-2">
              <ol class="setup-steps">
                <li>In the Shortcuts app, create a new shortcut named <strong>Add to Cask &amp; Cup</strong>.</li>
                <li>Open its settings (ⓘ) and turn on <strong>Show in Share Sheet</strong>, accepting <strong>Safari web pages</strong>.</li>
                <li>Add a <strong>Run JavaScript on Web Page</strong> action and replace its script with the one below.</li>
                <li>Add an <strong>Open URLs</strong> action after it.</li>
                <li>If asked, allow it under Settings → Apps → Shortcuts → Advanced → <strong>Allow Running Scripts</strong>.</li>
              </ol>
              <p class="mt-2">Then, on any coffee page in Safari: Share → <strong>Add to Cask &amp; Cup</strong>.</p>
              <v-btn class="mt-3" size="small" variant="tonal" color="primary" prepend-icon="mdi-content-copy" @click="copy(shortcut, 'Shortcut script')">
                Copy Shortcut script
              </v-btn>
            </v-expansion-panel-text>
          </v-expansion-panel>
          <v-expansion-panel>
            <v-expansion-panel-title>
              <v-icon size="small" class="mr-2">mdi-bookmark-outline</v-icon>Bookmarklet (Orion, Safari, desktop)
            </v-expansion-panel-title>
            <v-expansion-panel-text class="text-body-2">
              <p>
                <strong>Desktop:</strong> drag this to your bookmarks bar:
                <a :href="bookmarklet" class="bookmarklet-link" @click.prevent>Add to Cask &amp; Cup</a>
              </p>
              <p class="mt-2"><strong>Phone (Orion or Safari):</strong></p>
              <ol class="setup-steps">
                <li>Copy the bookmarklet below.</li>
                <li>Bookmark any page, then edit that bookmark: name it <strong>Add to Cask &amp; Cup</strong> and paste the copied code as its address.</li>
                <li>On a coffee page, open your bookmarks and tap it. (In Safari you can also type its name in the address bar and tap the bookmark suggestion.)</li>
              </ol>
              <v-btn class="mt-3" size="small" variant="tonal" color="primary" prepend-icon="mdi-content-copy" @click="copy(bookmarklet, 'Bookmarklet')">
                Copy bookmarklet
              </v-btn>
            </v-expansion-panel-text>
          </v-expansion-panel>
        </v-expansion-panels>
      </v-card-text>
    </v-card>
    <v-snackbar v-model="copied.show" :timeout="2500" location="bottom">{{ copied.text }}</v-snackbar>
  </v-dialog>
</template>

<script>
import { THEME_FAMILIES, themeNameFor, familyFromThemeName, isDarkThemeName, setStoredTheme } from "../theme";
import { bookmarkletCode, shortcutScript } from "../bookmarklet";

export default {
  props: {
    modelValue: {
      type: Boolean,
      default: false,
    },
  },
  emits: ["update:modelValue"],
  data() {
    const appUrl = window.location.origin + "/";
    return {
      THEME_FAMILIES,
      bookmarklet: bookmarkletCode(appUrl),
      shortcut: shortcutScript(appUrl),
      copied: { show: false, text: "" },
    };
  },
  computed: {
    currentFamily() {
      return familyFromThemeName(this.$vuetify.theme.global.name);
    },
    isDark() {
      return isDarkThemeName(this.$vuetify.theme.global.name);
    },
  },
  methods: {
    async copy(text, label) {
      try {
        await navigator.clipboard.writeText(text);
        this.copied = { show: true, text: `${label} copied` };
      } catch (e) {
        this.copied = { show: true, text: `Couldn't copy. Your browser blocked clipboard access.` };
      }
    },
    selectFamily(family) {
      const next = themeNameFor(family, this.isDark);
      this.$vuetify.theme.global.name = next;
      setStoredTheme(next);
    },
  },
};
</script>

<style scoped>
.setup-steps {
  padding-left: 1.25rem;
}
.setup-steps li {
  margin-bottom: 0.25rem;
}
.bookmarklet-link {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 8px;
  background: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-on-primary));
  text-decoration: none;
  font-weight: 600;
  cursor: grab;
}
.theme-swatch {
  display: inline-block;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  flex-shrink: 0;
  box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.15);
}
</style>
