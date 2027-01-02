<template>
  <v-card variant="elevated" elevation="2" class="py-3 pr-3" :class="reorderable ? 'pl-9' : 'pl-3'">
    <v-btn
      v-if="reorderable"
      class="drag-handle"
      icon
      size="small"
      variant="text"
      title="Drag to reorder"
      aria-label="Reorder: drag, or use the up and down arrow keys"
      @keydown.up.prevent="moveByKey($event, 'up')"
      @keydown.down.prevent="moveByKey($event, 'down')"
    >
      <v-icon>mdi-drag</v-icon>
    </v-btn>
    <div class="d-flex ga-3">
      <div class="bag-thumb flex-shrink-0 clickable-row" @click="$emit('view-beverage', bag.beverage_id)">
        <v-img
          v-if="bag.beverage?.has_image"
          :src="`/api/beverages/${bag.beverage_id}/image?v=${bag.beverage.image_version}`"
          width="64"
          min-height="64"
          max-height="96"
          class="rounded"
        ></v-img>
        <div v-else class="bag-thumb-placeholder rounded d-flex align-center justify-center">
          <v-icon :color="type" size="32">{{ config.icon }}</v-icon>
        </div>
      </div>

      <div class="flex-grow-1" style="min-width: 0;">
        <div class="d-flex align-start">
          <div class="flex-grow-1 clickable-row" style="min-width: 0;" @click="$emit('view-beverage', bag.beverage_id)">
            <div class="d-flex align-center ga-2 text-caption text-medium-emphasis" style="min-width: 0;">
              <span class="text-truncate">{{ bag.beverage?.brand }}</span>
              <span
                v-if="bag.beverage?.average_rating"
                class="d-inline-flex align-center flex-shrink-0"
                :title="`${bag.beverage.rating_scope === 'mine' ? 'Your average' : 'Average'} of ${bag.beverage.rating_count} rating${bag.beverage.rating_count === 1 ? '' : 's'}`"
              >
                <v-icon size="14" color="glow">mdi-star</v-icon>
                <span class="font-mono font-weight-bold text-high-emphasis ml-1">{{ bag.beverage.average_rating.toFixed(1) }}</span>
                <span class="ml-1">({{ bag.beverage.rating_count }})</span>
              </span>
            </div>
            <div class="font-display text-subtitle-1 font-weight-bold" style="line-height: 1.25;">{{ bag.beverage?.name }}</div>
          </div>
          <v-menu location="bottom end">
            <template #activator="{ props }">
              <v-btn v-bind="props" icon size="small" variant="text" aria-label="More actions">
                <v-icon>mdi-dots-vertical</v-icon>
              </v-btn>
            </template>
            <v-list density="compact">
              <v-list-item
                v-if="bag.undo"
                prepend-icon="mdi-undo"
                :title="`Undo ${undoLabel}`"
                :subtitle="`Back to ${statusLabel(bag.undo.from).toLowerCase()}`"
                @click="$emit('undo', bag)"
              ></v-list-item>
              <v-divider v-if="bag.undo"></v-divider>
              <template v-if="reorderable">
                <v-list-item prepend-icon="mdi-arrow-collapse-up" title="Move to top" @click="$emit('move', bag, 'top')"></v-list-item>
                <v-list-item prepend-icon="mdi-arrow-collapse-down" title="Move to bottom" @click="$emit('move', bag, 'bottom')"></v-list-item>
                <v-divider></v-divider>
              </template>
              <v-list-item v-if="type === 'cider' && section === 'stocked'" :prepend-icon="config.icon" title="Drink one" @click="$emit('drink', bag, false)"></v-list-item>
              <v-list-item v-if="type === 'cider' && section === 'stocked' && shelfCount > 1" prepend-icon="mdi-fridge-outline" :title="`Add all ${shelfCount} to fridge`" @click="$emit('fridge', bag, shelfCount)"></v-list-item>
              <v-list-item v-if="section === 'fridge'" prepend-icon="mdi-fridge-off-outline" :title="bag.quantity_cold > 1 ? 'Take one out of fridge' : 'Take out of fridge'" @click="$emit('fridge', bag, -1)"></v-list-item>
              <v-list-item
                v-for="to in secondaryTransitions"
                :key="to"
                :prepend-icon="statusIcon(to)"
                :title="transitionLabel(bag.status, to, type) + (inBoth ? ` (all ${bag.quantity_left})` : '')"
                @click="$emit('transition', bag, to)"
              ></v-list-item>
              <v-divider v-if="secondaryTransitions.length"></v-divider>
              <v-list-item v-if="onHand" prepend-icon="mdi-scale" title="Log a custom dose" @click="$emit('custom-dose', bag)"></v-list-item>
              <v-list-item v-if="onHand" prepend-icon="mdi-call-split" title="Split into portions" @click="$emit('split', bag)"></v-list-item>
              <v-list-item v-if="bag.draw_count" prepend-icon="mdi-history" title="Dose history" @click="$emit('history', bag)"></v-list-item>
              <v-list-item v-if="bag.url" prepend-icon="mdi-open-in-new" title="Open product page" :href="bag.url" target="_blank" rel="noopener"></v-list-item>
              <v-list-item v-if="type === 'cider'" prepend-icon="mdi-package-variant" :title="bag.pack ? 'Variety pack' : 'Group as a variety pack'" @click="$emit('pack', bag)"></v-list-item>
              <v-list-item prepend-icon="mdi-pencil" title="Edit" @click="$emit('edit', bag)"></v-list-item>
              <v-list-item v-if="bag.is_mine" prepend-icon="mdi-trash-can" title="Delete" base-color="error" @click="$emit('delete', bag)"></v-list-item>
            </v-list>
          </v-menu>
        </div>

        <div class="d-flex flex-wrap ga-1 mt-1">
          <v-chip
            v-if="groupCount > 1"
            size="x-small"
            variant="flat"
            color="coffee"
            prepend-icon="mdi-call-split"
            append-icon="mdi-chevron-down"
            title="Show each portion"
            @click="$emit('toggle-group')"
          >{{ groupCount }} × {{ formatGrams(bag.weight_g) }} portions</v-chip>
          <v-chip
            v-else-if="portion"
            size="x-small"
            variant="flat"
            color="coffee"
            prepend-icon="mdi-call-split"
            append-icon="mdi-chevron-up"
            title="Group these portions again"
            @click="$emit('toggle-group')"
          >Portion {{ portion.index }} of {{ portion.of }}</v-chip>
          <v-chip v-else-if="bag.parent_bag_id" size="x-small" variant="tonal" prepend-icon="mdi-call-split">Portion</v-chip>
          <v-chip v-if="bag.child_bag_ids.length" size="x-small" variant="tonal" prepend-icon="mdi-call-split">
            {{ bag.child_bag_ids.length }} portion{{ bag.child_bag_ids.length === 1 ? "" : "s" }} split off
          </v-chip>
          <v-chip v-if="bag.vendor" size="x-small" variant="tonal">{{ bag.vendor }}</v-chip>
          <v-chip v-if="bag.pack" size="x-small" variant="tonal" color="cider" prepend-icon="mdi-package-variant" title="Variety pack" @click="$emit('pack', bag)">{{ bag.pack.name }}</v-chip>
          <v-chip v-else-if="preReceipt && soldIn" size="x-small" variant="tonal" color="cider" prepend-icon="mdi-package-variant">Only in {{ soldIn }}</v-chip>
          <v-chip v-if="bag.price && preReceipt && !bag.pack" size="x-small" variant="tonal">
            <template v-if="bag.effective_discount_pct">
              <span class="text-decoration-line-through text-medium-emphasis mr-1">${{ bag.price.toFixed(2) }}</span>
              ${{ bag.effective_price.toFixed(2) }}
            </template>
            <template v-else>${{ bag.price.toFixed(2) }}</template>
          </v-chip>
          <v-chip
            v-if="bag.effective_discount_pct && preReceipt && !bag.pack"
            size="x-small"
            variant="tonal"
            color="success"
            prepend-icon="mdi-tag-outline"
            :title="bag.discount_is_auto ? 'Vendor discount from Settings' : 'Discount on this bag'"
          >{{ bag.effective_discount_pct }}% off</v-chip>
          <v-chip v-if="bag.weight_g && preReceipt" size="x-small" variant="tonal">{{ formatGrams(bag.weight_g) }}</v-chip>
          <v-chip v-if="packLabel(bag)" size="x-small" variant="tonal">{{ packLabel(bag) }}</v-chip>
          <v-chip v-if="releaseLabel(bag)" size="x-small" variant="tonal">{{ releaseLabel(bag) }}</v-chip>
          <v-chip v-if="sharingLabel" size="x-small" variant="tonal" color="primary" prepend-icon="mdi-account-multiple-outline">{{ sharingLabel }}</v-chip>
        </div>

        <div class="text-caption text-medium-emphasis mt-1 font-mono">
          <template v-for="(line, i) in infoLines" :key="i">
            <div>{{ line }}</div>
          </template>
        </div>

        <div v-if="type === 'cider' && bag.status === 'stocked'" class="mt-2">
          <v-progress-linear v-if="bag.quantity > 1" :model-value="(countHere / bag.quantity) * 100" color="cider" height="6" rounded></v-progress-linear>
          <div class="text-caption mt-1">
            <span class="font-mono font-weight-bold">{{ countHere }}</span>
            <span class="text-medium-emphasis">
              <template v-if="section === 'fridge'"> cold<template v-if="inBoth"> · {{ shelfCount }} more in stock</template></template>
              <template v-else-if="inBoth"> in stock · {{ bag.quantity_cold }} more in the fridge</template>
              <template v-else> left<template v-if="bag.quantity > 1"> of {{ bag.quantity }}</template></template>
            </span>
          </div>
        </div>
        <div v-if="type === 'whiskey' && bag.status === 'open'" class="mt-2">
          <v-progress-linear :model-value="fillPct" :color="fillPct <= 25 ? 'warning' : 'whiskey'" height="6" rounded></v-progress-linear>
          <div class="text-caption text-medium-emphasis mt-1">{{ fillLabel(fillPct) }}</div>
        </div>

        <div v-if="showRemaining" class="mt-2">
          <v-progress-linear
            :model-value="remainingPct"
            :color="remainingPct < 15 ? 'warning' : 'coffee'"
            height="6"
            rounded
          ></v-progress-linear>
          <div class="text-caption mt-1">
            <span class="font-mono font-weight-bold">{{ formatGrams(bag.remaining_g) }}</span>
            <span class="text-medium-emphasis"> left of {{ formatGrams(bag.weight_g - bag.split_g) }} · ~{{ cupsLeft }} cup{{ cupsLeft === 1 ? "" : "s" }}</span>
            <template v-if="lastDose">
              <span class="text-medium-emphasis"> · </span>
              <a
                href="#"
                class="text-medium-emphasis last-dose"
                title="Dose history"
                @click.prevent="$emit('history', bag)"
              >last dose {{ lastDose }}</a>
            </template>
          </div>
        </div>
      </div>
    </div>

    <div class="d-flex flex-wrap justify-end ga-2 mt-2">
      <v-btn
        v-if="showRecentUndo"
        variant="outlined"
        size="small"
        prepend-icon="mdi-undo"
        :loading="busy"
        @click="$emit('undo', bag)"
      >Undo {{ undoLabel }}</v-btn>
      <v-spacer v-if="showRecentUndo"></v-spacer>
      <v-btn
        v-if="bag.url && bag.status === 'wishlist'"
        :href="bag.url"
        target="_blank"
        rel="noopener"
        variant="tonal"
        color="primary"
        size="small"
        prepend-icon="mdi-cart-outline"
      >Buy{{ bag.vendor ? ` at ${bag.vendor}` : "" }}</v-btn>
      <v-btn
        v-if="section === 'fridge'"
        variant="flat"
        color="primary"
        size="small"
        :prepend-icon="config.icon"
        :loading="busy"
        @click="$emit('drink', bag, true)"
      >Drink one</v-btn>
      <v-btn
        v-if="type === 'cider' && section === 'stocked'"
        variant="flat"
        color="primary"
        size="small"
        prepend-icon="mdi-fridge-outline"
        :loading="busy"
        @click="$emit('fridge', bag, 1)"
      >Add to fridge</v-btn>
      <v-menu v-if="type === 'whiskey' && bag.status === 'open'" location="top end">
        <template #activator="{ props }">
          <v-btn v-bind="props" variant="tonal" color="whiskey" size="small" prepend-icon="mdi-gauge" :loading="busy">Set level</v-btn>
        </template>
        <v-list density="compact">
          <v-list-item
            v-for="level in fillLevels"
            :key="level.pct"
            :title="level.label"
            :active="level.pct === fillPct"
            @click="$emit('fill', bag, level.pct)"
          ></v-list-item>
          <v-divider></v-divider>
          <v-list-item title="Empty (finished)" @click="$emit('transition', bag, 'finished')"></v-list-item>
        </v-list>
      </v-menu>
      <template v-if="type === 'coffee' && bag.status === 'open'">
        <v-btn
          variant="tonal"
          color="coffee"
          size="small"
          prepend-icon="mdi-minus"
          :loading="busy"
          @click="$emit('draw', bag)"
        >{{ doseG }}g</v-btn>
        <v-btn
          variant="flat"
          color="primary"
          size="small"
          prepend-icon="mdi-coffee-outline"
          @click="$emit('log-cup', bag)"
        >Log a cup</v-btn>
      </template>
      <v-btn
        v-if="primaryTransition"
        :variant="bag.status === 'open' ? 'text' : 'flat'"
        color="primary"
        size="small"
        :prepend-icon="statusIcon(primaryTransition)"
        :loading="busy"
        @click="$emit('transition', bag, primaryTransition)"
      >{{ transitionLabel(bag.status, primaryTransition, type) }}</v-btn>
    </div>
  </v-card>
</template>

<script>
import {
  DEFAULT_DOSE_G,
  FILL_LEVELS,
  INVENTORY_TYPES,
  daysBetween,
  daysSince,
  fillLabel,
  formatGrams,
  formatShortDate,
  nameList,
  packLabel,
  releaseLabel,
  statusInfo,
  transitionLabel,
} from "../inventory";

export default {
  props: {
    bag: { type: Object, required: true },
    busy: { type: Boolean, default: false },
    // Identical portions shown as one card; actions apply to this bag (one of them).
    groupCount: { type: Number, default: 1 },
    // { index, of } when this portion is shown on its own from an expanded group.
    portion: { type: Object, default: null },
    // The part of the inventory this card is in: a status, or "fridge".
    section: { type: String, default: "" },
    // Shows the drag handle and "move" menu items.
    reorderable: { type: Boolean, default: false },
  },
  emits: ["drink", "fridge", "pack", "fill", "move", "toggle-group", "undo", "transition", "draw", "log-cup", "custom-dose", "split", "history", "edit", "delete", "view-beverage"],
  data() {
    return { doseG: DEFAULT_DOSE_G, fillLevels: FILL_LEVELS, now: Date.now() };
  },
  mounted() {
    // Keeps "12m ago" current while the page stays open.
    this.clock = setInterval(() => { this.now = Date.now(); }, 60000);
  },
  unmounted() {
    clearInterval(this.clock);
  },
  computed: {
    type() {
      return this.bag.beverage_type;
    },
    config() {
      return INVENTORY_TYPES[this.type];
    },
    fillPct() {
      return this.bag.fill_pct ?? 100;
    },
    soldIn() {
      return (this.bag.beverage?.details?.sold_in || []).join(" or ");
    },
    shelfCount() {
      return this.bag.quantity_left - this.bag.quantity_cold;
    },
    countHere() {
      return this.section === "fridge" ? this.bag.quantity_cold : this.shelfCount;
    },
    // Some in the fridge and some not, so there's a card for each.
    inBoth() {
      return this.type === "cider" && this.bag.quantity_cold > 0 && this.shelfCount > 0;
    },
    undoLabel() {
      const { from, to, action } = this.bag.undo;
      return transitionLabel(from, to, this.type, action).toLowerCase();
    },
    // With two cards, the button is on one of them (both have it in the menu).
    showRecentUndo() {
      return Boolean(this.bag.undo?.recent && !(this.inBoth && this.section === "stocked"));
    },
    sharingLabel() {
      if (!this.bag.is_mine) return `From ${this.bag.owner?.name}`;
      return this.bag.shared_with.length ? `Shared with ${nameList(this.bag.shared_with)}` : "";
    },
    // Coffee that can be dosed, split and so on.
    onHand() {
      return this.type === "coffee" && ["resting", "frozen", "open"].includes(this.bag.status);
    },
    preReceipt() {
      return ["wishlist", "ordered", "cancelled"].includes(this.bag.status);
    },
    primaryTransition() {
      // An open bag's main action is the dose button; finishing goes in the
      // menu unless it's (nearly) empty.
      if (this.type === "coffee" && this.bag.status === "open") {
        return this.bag.remaining_g !== null && this.bag.remaining_g < this.doseG ? "finished" : null;
      }
      return this.config.primary[this.bag.status] || null;
    },
    secondaryTransitions() {
      return (this.config.transitions[this.bag.status] || []).filter((to) => to !== this.primaryTransition);
    },
    showRemaining() {
      // Frozen bags only show the bar once doses have been drawn from them.
      return Boolean(this.onHand && this.bag.weight_g && (this.bag.status !== "frozen" || this.bag.used_g > 0));
    },
    remainingPct() {
      const total = (this.bag.weight_g || 0) - (this.bag.split_g || 0);
      if (!total) return 0;
      return Math.max(0, Math.min(100, (this.bag.remaining_g / total) * 100));
    },
    cupsLeft() {
      return Math.floor((this.bag.remaining_g || 0) / this.doseG);
    },
    // When the most recent dose was logged, as short relative wording.
    lastDose() {
      if (!this.bag.last_draw_at) return "";
      const days = daysSince(this.bag.last_draw_at);
      if (days <= 0) {
        // Same day: dose times are local, to the minute.
        const minutes = Math.floor((this.now - new Date(this.bag.last_draw_at)) / 60000);
        if (!(minutes >= 1)) return "just now";
        if (minutes < 60) return `${minutes}m ago`;
        const hours = Math.floor(minutes / 60);
        return `${hours} hour${hours === 1 ? "" : "s"} ago`;
      }
      if (days === 1) return "yesterday";
      if (days < 14) return `${days}d ago`;
      if (days < 60) return `${Math.round(days / 7)}w ago`;
      return `${Math.round(days / 30)}mo ago`;
    },
    infoLines() {
      const bag = this.bag;
      const lines = [];
      // Once a bag has been frozen, days off roast stops meaning much; how long
      // it rested before going into the freezer is what matters.
      const rested = daysBetween(bag.roast_date, bag.frozen_at);
      if (bag.roast_date && rested !== null && rested >= 0) {
        lines.push(`Roasted ${formatShortDate(bag.roast_date)} · rested ${rested} day${rested === 1 ? "" : "s"}`);
      } else if (bag.roast_date && (bag.status === "finished" || bag.status === "cancelled")) {
        // Days off roast keeps counting after the bag is gone; it means nothing here.
        lines.push(`Roasted ${formatShortDate(bag.roast_date)}`);
      } else if (bag.roast_date) {
        const off = daysSince(bag.roast_date);
        lines.push(`Roasted ${formatShortDate(bag.roast_date)} · ${off}d off roast`);
      }
      if (bag.status === "resting" && bag.ready_on) {
        const until = -daysSince(bag.ready_on);
        lines.push(until > 0 ? `Ready in ${until} day${until === 1 ? "" : "s"} (${formatShortDate(bag.ready_on)})` : "Rested · ready to open");
      }
      if (bag.status === "ordered" && bag.ordered_at) lines.push(`Ordered ${formatShortDate(bag.ordered_at)}`);
      if (bag.status === "stocked" && bag.received_at) lines.push(`Purchased ${formatShortDate(bag.received_at)}`);
      if (bag.status === "frozen" && bag.frozen_at) {
        lines.push(bag.thawed_at && !bag.opened_at
          ? `Frozen ${formatShortDate(bag.frozen_at)} · thawed ${formatShortDate(bag.thawed_at)} before`
          : `Frozen ${formatShortDate(bag.frozen_at)}`);
      }
      if (bag.status === "frozen" && bag.weight_g && !bag.used_g && this.groupCount === 1) lines.push(`${formatGrams(bag.remaining_g)} frozen`);
      if (bag.status === "open" && bag.opened_at) {
        const opened = daysSince(bag.opened_at);
        lines.push(`Opened ${opened === 0 ? "today" : `${opened}d ago`}`);
      }
      if (bag.status === "finished" && bag.finished_at) lines.push(`Finished ${formatShortDate(bag.finished_at)}`);
      if (bag.notes) lines.push(bag.notes);
      return lines;
    },
  },
  methods: {
    transitionLabel,
    formatGrams,
    packLabel,
    releaseLabel,
    fillLabel,
    async moveByKey(event, where) {
      const handle = event.currentTarget;
      this.$emit("move", this.bag, where);
      // Moving the card in the page can drop focus; keep it for the next press.
      await this.$nextTick();
      handle.focus();
    },
    statusLabel(status) {
      return statusInfo(status, this.type).label || status;
    },
    statusIcon(status) {
      return statusInfo(status, this.type).icon;
    },
  },
};
</script>

<style scoped>
.drag-handle {
  cursor: grab;
  touch-action: none;
  /* Centered on the full height of the card, in the space its wider left
     padding leaves. Tall and slim for an easy grab. */
  position: absolute;
  left: 4px;
  top: calc(50% - 32px);
  width: 28px;
  height: 64px;
  border-radius: 4px;
}
.last-dose {
  white-space: nowrap;
  color: inherit;
  text-decoration: underline dotted;
  text-underline-offset: 2px;
}
.bag-thumb-placeholder {
  width: 64px;
  height: 64px;
  background: rgb(var(--v-theme-surface-variant));
}
</style>
