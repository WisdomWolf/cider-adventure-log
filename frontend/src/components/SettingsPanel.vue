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
        <template v-if="isAdmin">
          <p class="text-overline text-medium-emphasis mb-2">Admin</p>
          <v-card variant="outlined" class="pa-3 mb-6 d-flex align-center clickable-row" @click="$emit('open-inbox')">
            <v-icon class="mr-3" color="primary">mdi-inbox-outline</v-icon>
            <div class="flex-grow-1">
              <div class="font-weight-bold">Feedback inbox</div>
              <div class="text-caption text-medium-emphasis">Bug reports and ideas from everyone</div>
            </div>
            <v-chip v-if="feedbackNew" size="small" color="error" variant="flat">{{ feedbackNew }} new</v-chip>
            <v-icon v-else>mdi-chevron-right</v-icon>
          </v-card>
        </template>

        <SharingSettings class="mb-6" />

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

        <p class="text-overline text-medium-emphasis mt-6 mb-1">Ratings in your inventory</p>
        <p class="text-body-2 mb-2">Whose ratings the stars on your bags, ciders and bottles average.</p>
        <v-btn-toggle
          :model-value="ratingScope"
          mandatory
          color="primary"
          variant="outlined"
          density="comfortable"
          divided
          :disabled="!ratingScope"
          @update:model-value="setRatingScope"
        >
          <v-btn value="mine" prepend-icon="mdi-account">Mine</v-btn>
          <v-btn value="everyone" prepend-icon="mdi-account-group">Everyone's</v-btn>
        </v-btn-toggle>

        <p class="text-overline text-medium-emphasis mt-6 mb-1">Shop discounts</p>
        <p class="text-body-2 mb-2">
          Your own discounts: taken off the list price of wishlist items from that shop while switched on, and saved with each one when you
          order it, so switching it off later doesn't change what you paid.
        </p>
        <div v-for="d in discounts" :key="d.id" class="d-flex align-center ga-2 mb-1">
          <v-switch
            :model-value="d.active"
            color="primary"
            density="compact"
            hide-details
            class="flex-grow-0"
            :aria-label="`${d.vendor} discount on`"
            @update:model-value="updateDiscount(d, { active: $event })"
          ></v-switch>
          <div class="flex-grow-1" style="min-width: 0;">
            <div class="font-weight-bold">{{ d.percent }}% off at {{ d.vendor }}</div>
            <div class="text-caption text-medium-emphasis text-truncate">
              {{ d.active ? "On" : "Off" }}{{ d.domain ? ` · ${d.domain}` : "" }}
            </div>
          </div>
          <v-btn icon size="small" variant="text" :aria-label="`Delete ${d.vendor} discount`" @click="deleteDiscount(d)">
            <v-icon>mdi-trash-can-outline</v-icon>
          </v-btn>
        </div>
        <div v-if="newDiscount.open" class="mt-2">
          <div class="d-flex ga-2">
            <v-text-field v-model="newDiscount.vendor" label="Shop" density="compact"></v-text-field>
            <v-text-field v-model="newDiscount.percent" label="%" type="number" min="0" max="100" density="compact" style="max-width: 90px;"></v-text-field>
          </div>
          <v-text-field v-model="newDiscount.domain" label="Website (optional)" placeholder="beanz.com" density="compact"></v-text-field>
          <div class="d-flex justify-end ga-2">
            <v-btn size="small" variant="text" @click="newDiscount.open = false">Cancel</v-btn>
            <v-btn
              size="small"
              color="primary"
              variant="flat"
              :disabled="!newDiscount.vendor || !(Number(newDiscount.percent) > 0)"
              @click="addDiscount"
            >Add</v-btn>
          </div>
        </div>
        <v-btn v-else size="small" variant="tonal" color="primary" prepend-icon="mdi-plus" class="mt-1" @click="newDiscount.open = true">
          Add discount
        </v-btn>

        <p class="text-overline text-medium-emphasis mt-6 mb-1">Brands</p>
        <p class="text-body-2 mb-2">
          Merge spellings of the same brand into one name. Their beverages, and bags bought from a shop with one of
          those names, all move to the name you keep.
        </p>
        <div v-for="group in duplicateGroups" :key="group.key" class="merge-suggestion pa-3 mb-2">
          <div class="text-caption text-medium-emphasis mb-1">Looks like the same brand</div>
          <div class="text-body-2 mb-2">
            <span v-for="(b, i) in group.brands" :key="b.name">{{ i ? " · " : "" }}<strong>{{ b.name }}</strong> ({{ b.count }})</span>
          </div>
          <v-btn size="small" color="primary" variant="flat" prepend-icon="mdi-merge" @click="startMerge(group.brands.map((b) => b.name))">
            Merge…
          </v-btn>
        </div>
        <v-expansion-panels variant="accordion" class="mb-2">
          <v-expansion-panel>
            <v-expansion-panel-title>
              <v-icon size="small" class="mr-2">mdi-tag-multiple-outline</v-icon>All brands
              <span class="font-mono text-caption text-medium-emphasis ml-2">{{ brands.length }}</span>
            </v-expansion-panel-title>
            <v-expansion-panel-text>
              <v-text-field v-model="brandFilter" label="Filter" density="compact" prepend-inner-icon="mdi-magnify" clearable hide-details class="mb-2"></v-text-field>
              <v-checkbox
                v-for="b in filteredBrands"
                :key="b.name"
                v-model="selectedBrands"
                :value="b.name"
                density="compact"
                hide-details
              >
                <template #label>
                  <span>{{ b.name }}</span>
                  <span class="text-caption text-medium-emphasis ml-2">{{ b.count }} · {{ b.types.join(", ") }}</span>
                </template>
              </v-checkbox>
              <v-btn
                class="mt-2"
                size="small"
                color="primary"
                variant="flat"
                prepend-icon="mdi-merge"
                :disabled="!selectedBrands.length"
                @click="startMerge(selectedBrands)"
              >{{ selectedBrands.length > 1 ? `Merge ${selectedBrands.length} brands…` : "Rename brand…" }}</v-btn>
            </v-expansion-panel-text>
          </v-expansion-panel>
        </v-expansion-panels>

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
    <v-dialog v-model="merge.open" max-width="420px">
      <v-card>
        <v-card-title class="font-display text-h6 font-weight-bold">
          {{ merge.brands.length > 1 ? "Merge brands" : "Rename brand" }}
        </v-card-title>
        <v-card-text>
          <p class="text-body-2 mb-3">
            {{ merge.brands.join(", ") }} ({{ mergeCount }} beverage{{ mergeCount === 1 ? "" : "s" }}) will all be named:
          </p>
          <v-combobox v-model="merge.into" :items="merge.brands" label="Brand name to keep" autofocus></v-combobox>
          <v-alert v-if="merge.error" type="error" variant="tonal" density="compact">{{ merge.error }}</v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="merge.open = false">Cancel</v-btn>
          <v-btn color="primary" variant="flat" :disabled="!(merge.into || '').trim()" :loading="merge.busy" @click="submitMerge">
            {{ merge.brands.length > 1 ? "Merge" : "Rename" }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
    <v-snackbar v-model="copied.show" :timeout="4000" color="primary" location="bottom">{{ copied.text }}</v-snackbar>
  </v-dialog>
</template>

<script>
import { THEME_FAMILIES, themeNameFor, familyFromThemeName, isDarkThemeName, setStoredTheme } from "../theme";
import axios from "@/axios";
import SharingSettings from "./SharingSettings.vue";
import { bookmarkletCode, shortcutScript } from "../bookmarklet";

const BRAND_SUFFIXES = /\b(coffee|roasters?|roastery|roasting|roastworks|company|co)\b/g;

function brandKey(name) {
  return (name || "")
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9 ]/g, " ")
    .replace(BRAND_SUFFIXES, " ")
    .replace(/\s+/g, "");
}

export default {
  components: { SharingSettings },
  props: {
    modelValue: {
      type: Boolean,
      default: false,
    },
    isAdmin: { type: Boolean, default: false },
    feedbackNew: { type: Number, default: 0 },
  },
  emits: ["update:modelValue", "open-inbox"],
  data() {
    const appUrl = window.location.origin + "/";
    return {
      THEME_FAMILIES,
      bookmarklet: bookmarkletCode(appUrl),
      shortcut: shortcutScript(appUrl),
      copied: { show: false, text: "" },
      discounts: [],
      ratingScope: null,
      newDiscount: { open: false, vendor: "", percent: "", domain: "" },
      brands: [],
      brandFilter: "",
      selectedBrands: [],
      merge: { open: false, brands: [], into: "", busy: false, error: "" },
    };
  },
  computed: {
    currentFamily() {
      return familyFromThemeName(this.$vuetify.theme.global.name);
    },
    // Brands whose names only differ by "&"/"and", punctuation, case or a
    // trailing "Coffee Roasters"-style suffix.
    duplicateGroups() {
      const groups = new Map();
      for (const b of this.brands) {
        const key = brandKey(b.name);
        if (!key) continue;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(b);
      }
      return [...groups.entries()]
        .filter(([, list]) => list.length > 1)
        .map(([key, list]) => ({ key, brands: [...list].sort((a, b) => b.count - a.count) }));
    },
    filteredBrands() {
      const q = (this.brandFilter || "").toLowerCase();
      return q ? this.brands.filter((b) => b.name.toLowerCase().includes(q)) : this.brands;
    },
    mergeCount() {
      return this.brands.filter((b) => this.merge.brands.includes(b.name)).reduce((n, b) => n + b.count, 0);
    },
    isDark() {
      return isDarkThemeName(this.$vuetify.theme.global.name);
    },
  },
  watch: {
    modelValue(open) {
      if (open) {
        this.loadDiscounts();
        this.loadBrands();
        this.loadPreferences();
      }
    },
  },
  methods: {
    async loadPreferences() {
      try {
        const { data } = await axios.get("/api/auth/me");
        this.ratingScope = data.preferences?.rating_scope || "mine";
      } catch (error) {
        this.ratingScope = "mine";
      }
    },
    async setRatingScope(scope) {
      const previous = this.ratingScope;
      this.ratingScope = scope;
      try {
        await axios.put("/api/auth/preferences", { rating_scope: scope });
      } catch (error) {
        this.ratingScope = previous;
        this.copied = { show: true, text: error.response?.data?.message || "Couldn't save that setting." };
      }
    },
    notify(text) {
      this.copied = { show: true, text };
    },
    async loadDiscounts() {
      try {
        const { data } = await axios.get("/api/vendor-discounts");
        this.discounts = data;
      } catch (e) {
        this.discounts = [];
      }
    },
    async updateDiscount(discount, changes) {
      try {
        const { data } = await axios.put(`/api/vendor-discounts/${discount.id}`, changes);
        Object.assign(discount, data);
      } catch (e) {
        this.notify(e.response?.data?.message || "Couldn't update the discount.");
      }
    },
    async addDiscount() {
      try {
        const { vendor, percent, domain } = this.newDiscount;
        const { data } = await axios.post("/api/vendor-discounts", { vendor, percent, domain });
        this.discounts.push(data);
        this.newDiscount = { open: false, vendor: "", percent: "", domain: "" };
      } catch (e) {
        this.notify(e.response?.data?.message || "Couldn't add the discount.");
      }
    },
    async deleteDiscount(discount) {
      if (!window.confirm(`Delete the ${discount.vendor} discount? Bags already ordered keep theirs.`)) return;
      try {
        await axios.delete(`/api/vendor-discounts/${discount.id}`);
        this.discounts = this.discounts.filter((d) => d.id !== discount.id);
      } catch (e) {
        this.notify("Couldn't delete the discount.");
      }
    },
    async loadBrands() {
      try {
        const { data } = await axios.get("/api/brands");
        this.brands = data;
        this.selectedBrands = this.selectedBrands.filter((name) => data.some((b) => b.name === name));
      } catch (e) {
        this.brands = [];
      }
    },
    startMerge(names) {
      // Default to the most-used spelling.
      const ranked = this.brands.filter((b) => names.includes(b.name)).sort((a, b) => b.count - a.count);
      this.merge = { open: true, brands: [...names], into: ranked[0]?.name || names[0], busy: false, error: "" };
    },
    async submitMerge() {
      this.merge.busy = true;
      this.merge.error = "";
      try {
        const { data } = await axios.post("/api/brands/merge", { brands: this.merge.brands, into: this.merge.into.trim() });
        this.merge.open = false;
        this.selectedBrands = [];
        await this.loadBrands();
        this.notify(`${data.beverages} beverage${data.beverages === 1 ? "" : "s"} now under ${data.into}`);
      } catch (e) {
        this.merge.error = e.response?.data?.message || e.message;
      } finally {
        this.merge.busy = false;
      }
    },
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
.merge-suggestion {
  border: 1px solid rgba(var(--v-theme-primary), 0.5);
  border-radius: 8px;
}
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
