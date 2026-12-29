<template>
  <v-dialog :model-value="modelValue" max-width="520px" persistent scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>Log a cup</span>
        <v-btn icon size="small" variant="text" aria-label="Close" @click="close">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-card-text>
        <!-- Where the coffee came from -->
        <v-select
          v-model="source"
          :items="sourceItems"
          label="Coffee"
          item-title="title"
          item-value="value"
        >
          <template #item="{ props, item }">
            <v-list-item v-bind="props" :subtitle="item.raw.subtitle"></v-list-item>
          </template>
        </v-select>

        <template v-if="selectedBag">
          <div class="text-caption text-medium-emphasis mt-n3 mb-3 font-mono">
            <template v-if="selectedBag.roast_date">Roasted {{ formatShortDate(selectedBag.roast_date) }} · {{ daysOffRoast }}d off roast</template>
            <template v-if="selectedBag.remaining_g !== null"> · {{ formatGrams(selectedBag.remaining_g) }} left</template>
          </div>

          <v-radio-group v-if="pendingDraws.length" v-model="doseMode" density="compact" class="mb-1" hide-details>
            <v-radio v-for="draw in pendingDraws" :key="draw.id" :value="draw.id" :label="drawLabel(draw)"></v-radio>
            <v-radio value="new" label="A new dose"></v-radio>
            <v-radio value="none" label="Don't take it from the bag"></v-radio>
          </v-radio-group>
          <v-switch
            v-else
            v-model="countsAgainstBag"
            color="primary"
            density="compact"
            hide-details
            label="Take this dose from the bag"
          ></v-switch>
          <v-text-field
            v-if="createsDraw"
            v-model="grams"
            label="Dose (g)"
            type="number"
            min="0"
            step="0.1"
            class="mt-3"
          ></v-text-field>
        </template>

        <template v-if="source === OUTSIDE">
          <v-autocomplete
            v-if="!presetBeverage"
            v-model="outsideBeverageId"
            :items="coffeeItems"
            label="Which coffee?"
            auto-select-first
          ></v-autocomplete>
          <v-text-field v-model="location" label="Where (café, friend's place…)" clearable></v-text-field>
        </template>

        <v-divider class="my-3"></v-divider>

        <v-text-field
          v-for="field in brewFields"
          :key="field.key"
          v-model="attributes[field.key]"
          :label="field.label"
          :type="field.type === 'number' ? 'number' : 'text'"
          clearable
        ></v-text-field>

        <div class="text-caption text-medium-emphasis">Rating</div>
        <v-rating v-model="score" color="glow" hover class="mb-2"></v-rating>
        <v-textarea v-model="comment" label="Notes" rows="2" auto-grow clearable></v-textarea>
        <v-text-field v-model="createdAt" label="Date &amp; time" type="datetime-local"></v-text-field>

        <v-checkbox
          v-if="selectedBag && selectedBag.status === 'open'"
          v-model="finishBag"
          label="This finished the bag"
          density="compact"
          hide-details
        ></v-checkbox>

        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-2">{{ error }}</v-alert>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="close">Cancel</v-btn>
        <v-btn color="primary" variant="flat" :loading="saving" :disabled="!canSave" @click="save">Save</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { BEVERAGE_TYPES } from "../beverageTypes";
import {
  DEFAULT_DOSE_G,
  daysSince,
  formatGrams,
  formatShortDate,
  nowLocalDatetime,
  todayLocalDate,
} from "../inventory";

const OUTSIDE = "outside";
// Brew settings default to whatever was used for the last coffee cup.
const STICKY_KEYS = ["grind_size", "brew_method", "water_ratio", "water_temp_c"];

export default {
  props: {
    modelValue: { type: Boolean, default: false },
    // On-hand bags (any coffee) that a cup can come from.
    bags: { type: Array, default: () => [] },
    // Bag to start with, e.g. the card the user tapped "Log a cup" on.
    presetBagId: { type: Number, default: null },
    // Limit to one coffee (from its detail page).
    presetBeverage: { type: Object, default: null },
    coffees: { type: Array, default: () => [] },
  },
  emits: ["update:modelValue", "saved"],
  data() {
    return {
      OUTSIDE,
      source: null,
      bagDetail: null,
      // The id of a dose already logged, "new", or "none".
      doseMode: "new",
      countsAgainstBag: true,
      grams: DEFAULT_DOSE_G,
      outsideBeverageId: null,
      location: "",
      attributes: {},
      score: null,
      comment: "",
      createdAt: "",
      finishBag: false,
      saving: false,
      error: "",
    };
  },
  computed: {
    candidateBags() {
      const bags = this.bags.filter((b) => ["open", "resting", "frozen"].includes(b.status));
      const filtered = this.presetBeverage ? bags.filter((b) => b.beverage_id === this.presetBeverage.id) : bags;
      // Open bags first, most recently used first.
      const rank = { open: 0, resting: 1, frozen: 2 };
      return [...filtered].sort(
        (a, b) => rank[a.status] - rank[b.status] || (b.last_draw_at || b.opened_at || "").localeCompare(a.last_draw_at || a.opened_at || "")
      );
    },
    sourceItems() {
      const items = this.candidateBags.map((bag) => ({
        value: bag.id,
        title: this.presetBeverage ? this.bagLabel(bag) : `${bag.beverage.brand} — ${bag.beverage.name}`,
        subtitle: this.presetBeverage ? "" : this.bagLabel(bag),
      }));
      items.push({ value: OUTSIDE, title: "Not from my inventory", subtitle: "Café cup, sample, a friend's bag…" });
      return items;
    },
    selectedBag() {
      return this.candidateBags.find((b) => b.id === this.source) || null;
    },
    // Doses logged today (e.g. with the 16g button) that this user hasn't
    // reviewed, newest first. With a shared bag, whoever made the cup, anyone
    // who tasted it can review it.
    pendingDraws() {
      if (!this.bagDetail || this.bagDetail.id !== this.source) return [];
      const today = todayLocalDate();
      return (this.bagDetail.draws || []).filter((d) => !d.reviewed_by_me && d.at.slice(0, 10) === today).reverse();
    },
    createsDraw() {
      if (!this.selectedBag) return false;
      return this.pendingDraws.length ? this.doseMode === "new" : this.countsAgainstBag;
    },
    daysOffRoast() {
      if (!this.selectedBag?.roast_date) return null;
      const cupDate = (this.createdAt || nowLocalDatetime()).slice(0, 10);
      return daysSince(this.selectedBag.roast_date) - daysSince(cupDate);
    },
    beverageId() {
      if (this.selectedBag) return this.selectedBag.beverage_id;
      return this.presetBeverage?.id || this.outsideBeverageId;
    },
    coffeeItems() {
      return this.coffees
        .map((c) => ({ value: c.id, title: `${c.brand} — ${c.name}` }))
        .sort((a, b) => a.title.localeCompare(b.title));
    },
    brewFields() {
      return BEVERAGE_TYPES.coffee.ratingAttributeFields;
    },
    canSave() {
      return !!this.score && !!this.beverageId && (!this.createsDraw || Number(this.grams) > 0);
    },
  },
  watch: {
    modelValue(open) {
      if (open) this.reset();
    },
    source() {
      this.loadBagDetail();
    },
  },
  methods: {
    formatGrams,
    formatShortDate,
    formatTime(iso) {
      return new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    },
    drawLabel(draw) {
      return `The ${formatGrams(draw.grams)} dose ${draw.is_mine ? "you" : draw.user} logged at ${this.formatTime(draw.at)}`;
    },
    // Most likely the user's own latest dose, else one nobody has reviewed.
    likelyDraw() {
      return this.pendingDraws.find((d) => d.is_mine) || this.pendingDraws.find((d) => !d.reviewed_by.length);
    },
    bagLabel(bag) {
      const parts = [bag.status === "open" ? "Open" : bag.status === "resting" ? "Resting" : "Frozen"];
      if (bag.parent_bag_id) parts.push("portion");
      if (bag.roast_date) parts.push(`roasted ${formatShortDate(bag.roast_date)}`);
      if (bag.remaining_g !== null) parts.push(`${formatGrams(bag.remaining_g)} left`);
      return parts.join(" · ");
    },
    async reset() {
      this.error = "";
      this.saving = false;
      this.score = null;
      this.comment = "";
      this.location = "";
      this.outsideBeverageId = null;
      this.finishBag = false;
      this.grams = DEFAULT_DOSE_G;
      this.countsAgainstBag = true;
      this.doseMode = "new";
      this.createdAt = nowLocalDatetime();
      this.attributes = {};
      this.bagDetail = null;
      const preset = this.candidateBags.find((b) => b.id === this.presetBagId);
      this.source = preset ? preset.id : this.candidateBags[0]?.id ?? OUTSIDE;
      this.loadBagDetail();
      await this.loadStickyAttributes();
    },
    async loadStickyAttributes() {
      try {
        const { data } = await axios.get("/api/ratings/last-attributes", { params: { type: "coffee" } });
        const defaults = {};
        for (const key of STICKY_KEYS) {
          if (data?.[key] !== undefined && data[key] !== null) defaults[key] = data[key];
        }
        // Don't clobber anything typed while this was loading.
        this.attributes = { ...defaults, ...this.attributes };
      } catch (error) {
        console.error("Error fetching last coffee settings:", error);
      }
    },
    async loadBagDetail() {
      const bagId = this.selectedBag?.id;
      if (!bagId) {
        this.bagDetail = null;
        return;
      }
      try {
        const { data } = await axios.get(`/api/bags/${bagId}`);
        if (this.source === bagId) {
          this.bagDetail = data;
          this.doseMode = this.likelyDraw()?.id ?? "new";
        }
      } catch (error) {
        console.error("Error loading bag:", error);
      }
    },
    close() {
      this.$emit("update:modelValue", false);
    },
    async save() {
      this.error = "";
      this.saving = true;
      const attributes = {};
      for (const [key, value] of Object.entries(this.attributes)) {
        if (value !== null && value !== undefined && value !== "") attributes[key] = value;
      }
      const payload = {
        score: this.score,
        comment: this.comment || "",
        created_at: this.createdAt,
        attributes,
      };
      if (this.selectedBag) {
        if (this.pendingDraws.some((d) => d.id === this.doseMode)) {
          payload.draw_id = this.doseMode;
        } else if (this.createsDraw) {
          payload.bag_id = this.selectedBag.id;
          payload.draw_grams = Number(this.grams);
        }
      } else if (this.location) {
        payload.consumption_location = this.location;
      }
      try {
        await axios.post(`/api/beverages/${this.beverageId}/ratings`, payload);
        if (this.finishBag && this.selectedBag) {
          await axios.post(`/api/bags/${this.selectedBag.id}/transition`, { to: "finished", at: this.createdAt });
        }
        this.$emit("saved", { beverageId: this.beverageId, bagId: this.selectedBag?.id || null });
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
