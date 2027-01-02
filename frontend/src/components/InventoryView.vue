<template>
  <div>
    <div class="d-flex align-center flex-wrap ga-2 mb-4">
      <div class="text-body-2 text-medium-emphasis">{{ summary }}</div>
      <v-spacer></v-spacer>
      <slot name="actions"></slot>
      <v-btn v-if="type === 'coffee'" variant="tonal" color="primary" prepend-icon="mdi-coffee-outline" @click="openCup()">Log a cup</v-btn>
      <v-btn color="primary" prepend-icon="mdi-plus" @click="openAddBag()">{{ config.add }}</v-btn>
    </div>

    <v-chip-group v-if="canFilter" v-model="filter" mandatory selected-class="text-primary" class="mb-2">
      <v-chip value="all" size="small" filter>Everything</v-chip>
      <v-chip value="shared" size="small" filter>Shared</v-chip>
      <v-chip value="private" size="small" filter>Just me</v-chip>
    </v-chip-group>

    <v-progress-linear v-if="loading && !bags.length" indeterminate color="primary" class="mb-4"></v-progress-linear>

    <template v-for="section in activeSections" :key="section.status">
      <div
        class="section-heading d-flex align-center ga-2 mt-5 mb-2"
        role="button"
        tabindex="0"
        :aria-expanded="!isCollapsed(section.status)"
        @click="toggleSection(section.status)"
        @keydown.enter.prevent="toggleSection(section.status)"
        @keydown.space.prevent="toggleSection(section.status)"
      >
        <v-icon size="small" :color="type">{{ section.icon }}</v-icon>
        <span class="font-display text-h6 font-weight-bold">{{ section.label }}</span>
        <span class="font-mono text-caption text-medium-emphasis">{{ section.count }}</span>
        <v-icon size="small" class="text-medium-emphasis">{{ isCollapsed(section.status) ? "mdi-chevron-down" : "mdi-chevron-up" }}</v-icon>
      </div>
      <v-row v-if="!isCollapsed(section.status)" v-sortable="section.status === 'wishlist' ? dropWishlistBag : null" dense>
        <v-col v-for="{ bag, count, groupKey, portion, packBags } in section.cards" :key="bag.id" cols="12" md="6">
          <PackCard
            v-if="packBags"
            :bags="packBags"
            :reorderable="section.count > 1 && !filtering"
            :busy="busyPackId === bag.pack.id"
            @purchase="purchasePack"
            @move="moveWishlistBag"
            @pack="openPack"
            @edit="openEditBag"
            @delete="confirmDeletePack"
            @view-beverage="$emit('view-beverage', $event)"
          />
          <BagCard
            v-else
            :bag="bag"
            :section="section.status"
            :group-count="count"
            :portion="portion"
            :reorderable="section.status === 'wishlist' && section.count > 1 && !filtering"
            @move="moveWishlistBag"
            @toggle-group="toggleGroup(groupKey)"
            @undo="undo"
            :busy="busyBagId === bag.id"
            @transition="transition"
            @draw="quickDraw"
            @drink="drink"
            @fridge="moveToFridge"
            @fill="setFill"
            @log-cup="openCup"
            @custom-dose="openDose"
            @split="openSplit"
            @history="openHistory"
            @edit="openEditBag"
            @pack="openPack"
            @delete="confirmDelete"
            @view-beverage="$emit('view-beverage', $event)"
          />
        </v-col>
      </v-row>
    </template>

    <div v-if="!loading && !bags.length" class="text-center text-medium-emphasis py-10">
      <v-icon size="48" class="mb-2">{{ config.icon }}</v-icon>
      <div>{{ config.empty }}</div>
    </div>

    <v-expansion-panels v-if="pastBags.length" class="mt-6" variant="accordion">
      <v-expansion-panel>
        <v-expansion-panel-title>
          <v-icon size="small" class="mr-2">mdi-archive-outline</v-icon>
          Finished &amp; cancelled
          <span class="font-mono text-caption text-medium-emphasis ml-2">{{ pastBags.length }}</span>
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <v-row dense>
            <v-col v-for="bag in pastBags" :key="bag.id" cols="12" md="6">
              <BagCard
                :bag="bag"
                :busy="busyBagId === bag.id"
                @transition="transition"
                @undo="undo"
                @history="openHistory"
                @edit="openEditBag"
                @pack="openPack"
                @delete="confirmDelete"
                @view-beverage="$emit('view-beverage', $event)"
              />
            </v-col>
          </v-row>
        </v-expansion-panel-text>
      </v-expansion-panel>
    </v-expansion-panels>

    <BagFormDialog
      :type="type"
      v-model="form.open"
      :bag="form.bag"
      :preset-beverage="form.presetBeverage"
      :prefill="form.prefill"
      :beverages="beverages"
      :vendors="vendors"
      :auto-lookup="form.autoLookup"
      @saved="onBagSaved"
      @beverage-saved="refresh"
      @add-pack="addingPack = true"
    />

    <AddPackDialog v-if="type === 'cider'" v-model="addingPack" :beverages="beverages" @saved="onPackSaved" />
    <VarietyPackDialog v-if="type === 'cider'" v-model="pack.open" :bag="pack.bag" :bags="bags" @saved="onPackSaved" />

    <CupDialog
      v-if="type === 'coffee'"
      v-model="cup.open"
      :bags="bags"
      :preset-bag-id="cup.bagId"
      :coffees="beverages"
      @saved="onCupSaved"
    />

    <!-- Custom dose, or changing one already logged -->
    <v-dialog v-model="dose.open" max-width="400px">
      <v-card v-if="dose.bag">
        <v-card-title class="font-display text-h6 font-weight-bold">{{ dose.draw ? "Edit dose" : "Log a dose" }}</v-card-title>
        <v-card-subtitle>{{ bagTitle(dose.bag) }}</v-card-subtitle>
        <v-card-text>
          <v-text-field v-model="dose.grams" label="Grams" type="number" min="0" step="0.1" autofocus></v-text-field>
          <v-text-field v-model="dose.at" label="When" type="datetime-local"></v-text-field>
          <div v-if="dose.draw?.reviewed_by.length" class="text-caption text-medium-emphasis">Reviews of this cup keep their own date.</div>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="dose.open = false">Cancel</v-btn>
          <v-btn color="primary" variant="flat" :disabled="!(Number(dose.grams) > 0) || !dose.at" :loading="dose.saving" @click="submitDose">{{ dose.draw ? "Save" : "Log" }}</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <!-- Split into portions -->
    <v-dialog v-model="split.open" max-width="440px">
      <v-card v-if="split.bag">
        <v-card-title class="font-display text-h6 font-weight-bold">Split into portions</v-card-title>
        <v-card-subtitle>{{ bagTitle(split.bag) }}</v-card-subtitle>
        <v-card-text>
          <div v-for="(portion, i) in split.portions" :key="i" class="d-flex align-center ga-2">
            <v-text-field v-model="portion.weight_g" :label="`Portion ${i + 1} (g)`" type="number" min="0"></v-text-field>
            <v-btn icon size="small" variant="text" :disabled="split.portions.length === 1" aria-label="Remove portion" class="mb-5" @click="split.portions.splice(i, 1)">
              <v-icon>mdi-minus-circle-outline</v-icon>
            </v-btn>
          </div>
          <v-btn variant="tonal" size="small" prepend-icon="mdi-plus" class="mb-4" @click="addPortion">Add portion</v-btn>
          <v-select v-model="split.status" :items="portionStatusOptions" label="Portions go to"></v-select>
          <div class="text-body-2">
            <template v-if="split.bag.remaining_g !== null">
              <span class="font-mono font-weight-bold">{{ formatGrams(splitLeftover) }}</span>
              stays in this bag ({{ formatGrams(splitTotal) }} split off of {{ formatGrams(split.bag.remaining_g) }}).
            </template>
            <template v-else>{{ formatGrams(splitTotal) }} split off.</template>
          </div>
          <v-alert v-if="split.error" type="error" variant="tonal" density="compact" class="mt-2">{{ split.error }}</v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="split.open = false">Cancel</v-btn>
          <v-btn color="primary" variant="flat" :disabled="!splitValid" @click="submitSplit">Split</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <!-- Dose history -->
    <v-dialog v-model="history.open" max-width="480px" scrollable>
      <v-card v-if="history.bag">
        <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
          <span>Dose history</span>
          <v-btn icon size="small" variant="text" aria-label="Close" @click="history.open = false"><v-icon>mdi-close</v-icon></v-btn>
        </v-card-title>
        <v-card-subtitle>{{ bagTitle(history.bag) }}</v-card-subtitle>
        <v-card-text>
          <v-list density="compact">
            <v-list-item v-for="draw in [...(history.bag.draws || [])].reverse()" :key="draw.id" @click="openEditDose(draw)">
              <v-list-item-title class="font-mono">{{ formatGrams(draw.grams) }}</v-list-item-title>
              <v-list-item-subtitle class="dose-details">
                {{ formatDateTime(draw.at) }} · {{ draw.user }}<template v-if="draw.reviewed_by.length"> · {{ reviewedLabel(draw) }}</template>
              </v-list-item-subtitle>
              <template #append>
                <v-icon size="small" class="text-medium-emphasis mr-2" role="img" aria-label="Edit dose">mdi-pencil</v-icon>
                <v-btn icon size="x-small" variant="text" color="error" aria-label="Delete dose" @click.stop="deleteDraw(draw)" @keydown.enter.stop @keydown.space.stop>
                  <v-icon>mdi-trash-can</v-icon>
                </v-btn>
              </template>
            </v-list-item>
          </v-list>
        </v-card-text>
      </v-card>
    </v-dialog>

    <!-- Delete confirmation -->
    <v-dialog v-model="remove.open" max-width="400px">
      <v-card v-if="remove.bag">
        <v-card-title class="font-display text-h6 font-weight-bold">{{ remove.packBags ? "Delete from your wishlist?" : config.deleteTitle }}</v-card-title>
        <v-card-text>
          <template v-if="remove.packBags">{{ remove.bag.pack.name }} and its {{ remove.packBags.length }} flavor{{ remove.packBags.length === 1 ? "" : "s" }} will be removed from your wishlist. The ciders themselves and any ratings stay. This can't be undone.</template>
          <template v-else-if="type !== 'coffee'">{{ bagTitle(remove.bag) }} will be removed from your inventory. Ratings stay. This can't be undone.</template>
          <template v-else>{{ bagTitle(remove.bag) }} and its {{ remove.bag.draw_count }} logged dose{{ remove.bag.draw_count === 1 ? "" : "s" }} will be deleted.
          Reviews stay, but lose their link to this bag. This can't be undone.</template>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="remove.open = false">Cancel</v-btn>
          <v-btn color="error" variant="flat" @click="deleteBag">Delete</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-snackbar v-model="snackbar.show" :timeout="snackbar.undo ? 10000 : 4000" :color="snackbar.error ? 'error' : 'primary'" location="bottom">
      {{ snackbar.text }}
      <template #actions>
        <v-btn v-if="snackbar.undo" variant="outlined" @click="runUndo">Undo</v-btn>
      </template>
    </v-snackbar>
  </div>
</template>

<script>
import Sortable from "sortablejs";
import axios from "@/axios";
import AddPackDialog from "./AddPackDialog.vue";
import BagCard from "./BagCard.vue";
import BagFormDialog from "./BagFormDialog.vue";
import CupDialog from "./CupDialog.vue";
import PackCard from "./PackCard.vue";
import VarietyPackDialog from "./VarietyPackDialog.vue";
import {
  DEFAULT_DOSE_G,
  INVENTORY_TYPES,
  fillLabel,
  formatGrams,
  inSection,
  nameList,
  nowLocalDatetime,
  statusInfo,
  transitionLabel,
} from "../inventory";

// Coffee's key predates the other types.
const collapsedKey = (type) => `cask-and-cup:collapsed-bag-sections${type === "coffee" ? "" : `:${type}`}`;

function loadCollapsedSections(type) {
  try {
    const saved = JSON.parse(localStorage.getItem(collapsedKey(type)) || "[]");
    return Array.isArray(saved) ? saved : [];
  } catch (e) {
    return [];
  }
}

// Bags not placed in the wishlist yet have no rank and come first.
const wishlistRank = (bag) => bag.wishlist_rank ?? -Number.MAX_VALUE;

// Lets the element's children be dragged by their .drag-handle. The value is
// called with (from, to) indexes on a drop; without one, nothing is draggable.
const sortable = {
  mounted(el, { value: onDrop }) {
    if (!onDrop) return;
    let next = null;
    el.sortable = Sortable.create(el, {
      handle: ".drag-handle",
      animation: 150,
      // Same drag behaviour on every device, rather than native drag and drop.
      forceFallback: true,
      fallbackTolerance: 3,
      scrollSensitivity: 80,
      ghostClass: "bag-drop-target",
      onChoose: ({ item }) => {
        next = item.nextSibling;
      },
      onEnd: ({ item, oldIndex, newIndex }) => {
        // Put the element back: Vue moves it when the data changes.
        el.insertBefore(item, next);
        if (oldIndex !== newIndex) onDrop(oldIndex, newIndex);
      },
    });
  },
  beforeUnmount(el) {
    el.sortable?.destroy();
  },
};

export default {
  components: { AddPackDialog, BagCard, BagFormDialog, CupDialog, PackCard, VarietyPackDialog },
  directives: { sortable },
  props: {
    // Which beverage type's inventory to show. Doesn't change once mounted.
    type: { type: String, default: "coffee" },
    // { url, page } collected by the bookmarklet/Shortcut on a product page.
    pendingImport: { type: Object, default: null },
  },
  emits: ["view-beverage", "import-opened", "loaded"],
  data() {
    return {
      bags: [],
      beverages: [],
      // Show everything, only shared bags, or only the ones nobody else sees.
      filter: "all",
      loading: false,
      busyBagId: null,
      busyPackId: null,
      addingPack: false,
      // Portion groups the user has expanded to see each portion on its own.
      expandedGroups: [],
      // Status sections the user has folded away; remembered on this device.
      collapsedSections: loadCollapsedSections(this.type),
      form: { open: false, bag: null, presetBeverage: null, prefill: null, autoLookup: null },
      cup: { open: false, bagId: null },
      pack: { open: false, bag: null },
      // `draw` is the logged dose being changed, or null for a new one.
      dose: { open: false, bag: null, draw: null, grams: DEFAULT_DOSE_G, at: "", saving: false },
      split: { open: false, bag: null, portions: [], status: "frozen", error: "" },
      history: { open: false, bag: null },
      // `packBags`: a whole variety pack on the wishlist instead of one bag.
      remove: { open: false, bag: null, packBags: null },
      snackbar: { show: false, text: "", undo: null, error: false },
      portionStatusOptions: ["frozen", "resting", "open"].map((value) => ({ value, title: statusInfo(value).label })),
    };
  },
  computed: {
    config() {
      return INVENTORY_TYPES[this.type];
    },
    canFilter() {
      const shared = this.bags.filter(this.isShared).length;
      return shared > 0 && shared < this.bags.length;
    },
    filtering() {
      return this.canFilter && this.filter !== "all";
    },
    visibleBags() {
      return this.filtering ? this.bags.filter((b) => this.isShared(b) === (this.filter === "shared")) : this.bags;
    },
    activeSections() {
      return this.config.activeStatuses.map((status) => {
        const bags = this.sortedBags(this.visibleBags.filter((b) => inSection(b, status)), status);
        const cards = status === "wishlist" ? this.groupPacks(bags).map((packBags) => ({
          bag: packBags[0], count: 1, packBags: packBags[0].pack && packBags,
        })) : this.groupPortions(bags);
        return { status, ...statusInfo(status, this.type), count: status === "wishlist" ? cards.length : bags.length, cards };
      }).filter((section) => section.count);
    },
    // In the order shown: each item is a bag on its own, or a variety pack's.
    wishlist() {
      return this.groupPacks(this.sortedBags(this.bags.filter((b) => b.status === "wishlist"), "wishlist"));
    },
    pastBags() {
      return this.visibleBags
        .filter((b) => b.status === "finished" || b.status === "cancelled")
        .sort((a, b) => (b.finished_at || b.created_at || "").localeCompare(a.finished_at || a.created_at || ""));
    },
    onHandGrams() {
      return this.visibleBags
        .filter((b) => ["open", "resting", "frozen"].includes(b.status))
        .reduce((sum, b) => sum + (b.remaining_g || 0), 0);
    },
    summary() {
      const counts = this.activeSections.map(({ count, label }) => `${count} ${label.toLowerCase()}`);
      if (!counts.length) return "";
      const line = counts.join(" · ");
      if (this.type === "coffee") return `${line} — ${formatGrams(this.onHandGrams)} on hand`;
      const stocked = this.visibleBags.filter((b) => b.status === "stocked");
      const total = (field) => stocked.reduce((sum, b) => sum + (b[field] || 0), 0);
      return this.type === "cider" && stocked.length ? `${line} — ${total("quantity_cold")} of ${total("quantity_left")} cold` : line;
    },
    vendors() {
      return [...new Set(this.bags.map((b) => b.vendor).filter(Boolean))].sort();
    },
    splitTotal() {
      return this.split.portions.reduce((sum, p) => sum + (Number(p.weight_g) || 0), 0);
    },
    splitLeftover() {
      return (this.split.bag?.remaining_g ?? 0) - this.splitTotal;
    },
    splitValid() {
      if (!this.split.portions.length || this.split.portions.some((p) => !(Number(p.weight_g) > 0))) return false;
      return this.split.bag?.remaining_g === null || this.splitLeftover >= -0.01;
    },
  },
  watch: {
    pendingImport: {
      immediate: true,
      handler(data) {
        if (!data) return;
        this.openAddBag({ autoLookup: data });
        this.$emit("import-opened");
      },
    },
  },
  mounted() {
    this.refresh();
  },
  methods: {
    formatGrams,
    isShared(bag) {
      return !bag.is_mine || bag.shared_with.length > 0;
    },
    // Just "reviewed" when it's the review of whoever made the cup.
    reviewedLabel(draw) {
      const own = draw.reviewed_by.length === 1 && draw.reviewed_by[0].id === draw.user_id;
      return own ? "reviewed" : `reviewed by ${nameList(draw.reviewed_by)}`;
    },
    bagTitle(bag) {
      return bag?.beverage ? `${bag.beverage.brand} — ${bag.beverage.name}` : "";
    },
    formatDateTime(iso) {
      return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    },
    // Identical portions split from the same bag (same weight and status,
    // same dates, nothing drawn) collapse into one card whose actions act on
    // one of them. A portion whose history differs (e.g. thawed and refrozen)
    // gets its own card. An expanded group shows every portion separately.
    groupPortions(bags) {
      const groups = new Map();
      const order = [];
      for (const bag of bags) {
        if (bag.parent_bag_id && !bag.used_g && !bag.child_bag_ids.length) {
          const key = [bag.parent_bag_id, bag.weight_g, bag.status, bag.frozen_at, bag.thawed_at, bag.opened_at].join("|");
          if (!groups.has(key)) {
            groups.set(key, []);
            order.push({ key });
          }
          groups.get(key).push(bag);
        } else {
          order.push({ bag });
        }
      }
      const cards = [];
      for (const item of order) {
        if (item.bag) {
          cards.push({ bag: item.bag, count: 1 });
          continue;
        }
        const members = groups.get(item.key);
        if (members.length === 1) {
          cards.push({ bag: members[0], count: 1 });
        } else if (this.expandedGroups.includes(item.key)) {
          members.forEach((bag, i) => cards.push({
            bag, count: 1, groupKey: item.key, portion: { index: i + 1, of: members.length },
          }));
        } else {
          cards.push({ bag: members[0], count: members.length, groupKey: item.key });
        }
      }
      return cards;
    },
    // Lists of bags: those in the same variety pack together, where the first
    // of them was, and every other bag by itself.
    groupPacks(bags) {
      const groups = new Map();
      for (const bag of bags) {
        const key = bag.pack ? `pack-${bag.pack.id}` : bag.id;
        groups.set(key, [...(groups.get(key) || []), bag]);
      }
      return [...groups.values()];
    },
    isCollapsed(status) {
      return this.collapsedSections.includes(status);
    },
    toggleSection(status) {
      this.collapsedSections = this.isCollapsed(status)
        ? this.collapsedSections.filter((s) => s !== status)
        : [...this.collapsedSections, status];
      try {
        localStorage.setItem(collapsedKey(this.type), JSON.stringify(this.collapsedSections));
      } catch (e) {
        // Storage unavailable (private mode); the sections just won't stay folded.
      }
    },
    toggleGroup(key) {
      const i = this.expandedGroups.indexOf(key);
      if (i >= 0) this.expandedGroups.splice(i, 1);
      else this.expandedGroups.push(key);
    },
    sortedBags(bags, status) {
      if (status === "open") {
        // Most recently dosed first, so the bag in use is on top; open bags
        // with no cups logged yet follow, oldest opened first.
        return [...bags].sort(
          (a, b) =>
            (b.last_draw_at || "").localeCompare(a.last_draw_at || "") ||
            (a.opened_at || "").localeCompare(b.opened_at || "")
        );
      }
      if (status === "wishlist") {
        // The user's own order; bags not placed yet come first, newest on top.
        return [...bags].sort(
          (a, b) =>
            wishlistRank(a) - wishlistRank(b) ||
            (b.created_at || "").localeCompare(a.created_at || "") ||
            b.id - a.id
        );
      }
      const key = {
        resting: (b) => b.ready_on || b.received_at,
        frozen: (b) => b.frozen_at,
        ordered: (b) => b.ordered_at,
        stocked: (b) => b.received_at,
        fridge: (b) => b.received_at,
      }[status];
      // Oldest first, to use those first.
      return [...bags].sort((a, b) => (key(a) || "").localeCompare(key(b) || ""));
    },
    moveWishlistBag(bag, where) {
      const from = this.wishlist.findIndex((group) => group.some((b) => b.id === bag.id));
      const last = this.wishlist.length - 1;
      const to = { top: 0, up: from - 1, down: from + 1, bottom: last }[where];
      if (from >= 0 && to >= 0 && to <= last && to !== from) this.dropWishlistBag(from, to);
    },
    dropWishlistBag(from, to) {
      const groups = [...this.wishlist];
      groups.splice(to, 0, ...groups.splice(from, 1));
      const ids = groups.flat().map((b) => b.id);
      for (const bag of this.bags) {
        const rank = ids.indexOf(bag.id);
        if (rank >= 0) bag.wishlist_rank = rank;
      }
      // One save at a time, so quick moves can't be stored out of order.
      this.orderSave = (this.orderSave || Promise.resolve()).then(() => this.saveWishlistOrder(ids));
    },
    async saveWishlistOrder(ids) {
      try {
        await axios.put("/api/bags/wishlist-order", { bag_ids: ids });
      } catch (error) {
        await this.refresh();
        this.notify(`Couldn't save the wishlist order: ${error.response?.data?.message || error.message}`, { error: true });
      }
    },
    async refresh() {
      this.loading = true;
      try {
        const [{ data: bags }, { data: beverages }] = await Promise.all([
          axios.get("/api/bags", { params: { type: this.type } }),
          axios.get("/api/beverages", { params: { type: this.type } }),
        ]);
        this.bags = bags;
        this.beverages = beverages;
        this.$emit("loaded", bags.length);
      } catch (error) {
        this.notify(`Couldn't load inventory: ${error.response?.data?.message || error.message}`, { error: true });
      } finally {
        this.loading = false;
      }
    },
    replaceBag(bag) {
      const i = this.bags.findIndex((b) => b.id === bag.id);
      if (i >= 0) this.bags.splice(i, 1, bag);
      else this.bags.unshift(bag);
    },
    notify(text, { undo = null, error = false } = {}) {
      this.snackbar = { show: true, text, undo, error };
    },
    async runUndo() {
      const undo = this.snackbar.undo;
      this.snackbar.show = false;
      if (undo) await undo();
    },
    openAddBag({ presetBeverage = null, prefill = null, autoLookup = null } = {}) {
      this.form = { open: true, bag: null, presetBeverage, prefill, autoLookup };
    },
    openEditBag(bag) {
      this.form = { open: true, bag, presetBeverage: null, prefill: null, autoLookup: null };
    },
    openPack(bag) {
      this.pack = { open: true, bag };
    },
    async onPackSaved(text) {
      await this.refresh();
      this.notify(text);
    },
    async onBagSaved(bag, { imageSkipped = false } = {}) {
      // A new coffee may have been created along with the bag.
      await this.refresh();
      this.notify(imageSkipped ? `Saved ${this.bagTitle(bag)}, but its image couldn't be downloaded` : `Saved ${this.bagTitle(bag)}`);
    },
    async transition(bag, to) {
      this.busyBagId = bag.id;
      try {
        const { data } = await axios.post(`/api/bags/${bag.id}/transition`, { to, at: nowLocalDatetime() });
        this.replaceBag(data);
        this.notify(`${this.bagTitle(bag)}: ${transitionLabel(bag.status, to, this.type).toLowerCase()}`, {
          undo: data.undo ? () => this.undo(data) : null,
        });
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      } finally {
        this.busyBagId = null;
      }
    },
    async purchasePack(bags) {
      const { pack } = bags[0];
      this.busyPackId = pack.id;
      try {
        const { data } = await axios.post(`/api/packs/${pack.id}/purchase`, { at: nowLocalDatetime() });
        data.forEach(this.replaceBag);
        this.notify(`${pack.name}: purchased`, { undo: () => this.undoPurchase(data) });
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
        await this.refresh();
      } finally {
        this.busyPackId = null;
      }
    },
    async undoPurchase(bags) {
      try {
        for (const bag of bags) this.replaceBag((await axios.post(`/api/bags/${bag.id}/undo`)).data);
        this.notify(`${bags[0].pack.name} is back on your wishlist`);
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
        await this.refresh();
      }
    },
    async drink(bag, cold) {
      this.busyBagId = bag.id;
      try {
        const { data } = await axios.post(`/api/bags/${bag.id}/drink`, { at: nowLocalDatetime(), cold });
        this.replaceBag(data);
        const left = data.quantity_left ? `${data.quantity_left} left` : "that was the last one";
        this.notify(`Enjoy the ${bag.beverage.name} · ${left}`, { undo: () => this.undo(data) });
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
        await this.refresh(); // someone it's shared with may have had the last one
      } finally {
        this.busyBagId = null;
      }
    },
    // Takes them out if `count` is negative.
    async moveToFridge(bag, count) {
      this.busyBagId = bag.id;
      try {
        const { data } = await axios.post(`/api/bags/${bag.id}/fridge`, { count });
        this.replaceBag(data);
        const what = `${bag.quantity_left > 1 ? `${Math.abs(count)} × ` : ""}${bag.beverage.name}`;
        this.notify(count > 0 ? `${what} added to the fridge` : `${what} taken out of the fridge`, { undo: () => this.undo(data) });
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
        await this.refresh(); // someone it's shared with may have changed it
      } finally {
        this.busyBagId = null;
      }
    },
    async setFill(bag, pct) {
      this.busyBagId = bag.id;
      try {
        const { data } = await axios.put(`/api/bags/${bag.id}`, { fill_pct: pct });
        this.replaceBag(data);
        this.notify(`${bag.beverage.name}: ${fillLabel(pct).toLowerCase()}`);
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      } finally {
        this.busyBagId = null;
      }
    },
    async undo(bag) {
      if (!bag.undo) return;
      const label = transitionLabel(bag.undo.from, bag.undo.to, this.type, bag.undo.action).toLowerCase();
      this.busyBagId = bag.id;
      try {
        const { data } = await axios.post(`/api/bags/${bag.id}/undo`);
        this.replaceBag(data);
        this.notify(`Undid ${label} · back to ${statusInfo(data.status, this.type).label.toLowerCase()}`);
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      } finally {
        this.busyBagId = null;
      }
    },
    async logDraw(bag, grams, at) {
      this.busyBagId = bag.id;
      try {
        const { data } = await axios.post(`/api/bags/${bag.id}/draws`, { grams, at });
        this.replaceBag(data.bag);
        this.notify(`Logged ${formatGrams(data.draw.grams)} from ${bag.beverage.name}`, {
          undo: () => this.deleteDraw(data.draw, { quiet: true }),
        });
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      } finally {
        this.busyBagId = null;
      }
    },
    openCup(bag = null) {
      this.cup = { open: true, bagId: bag?.id ?? null };
    },
    async onCupSaved() {
      await this.refresh();
      this.notify("Cup logged");
    },
    quickDraw(bag) {
      this.logDraw(bag, DEFAULT_DOSE_G, nowLocalDatetime());
    },
    openDose(bag) {
      this.dose = { open: true, bag, draw: null, grams: DEFAULT_DOSE_G, at: nowLocalDatetime(), saving: false };
    },
    openEditDose(draw) {
      // Opens over the dose history, which shows the result afterwards.
      this.dose = { open: true, bag: this.history.bag, draw, grams: draw.grams, at: draw.at.slice(0, 16), saving: false };
    },
    async submitDose() {
      if (this.dose.draw) {
        await this.saveDose();
        return;
      }
      this.dose.open = false;
      await this.logDraw(this.dose.bag, Number(this.dose.grams), this.dose.at);
    },
    async saveDose() {
      const { draw, grams, at } = this.dose;
      const changes = {};
      if (Number(grams) !== draw.grams) changes.grams = Number(grams);
      // The field has no seconds; don't drop them from a time left as it was.
      if (at !== draw.at.slice(0, 16)) changes.at = at;
      if (!Object.keys(changes).length) {
        this.dose.open = false;
        return;
      }
      this.dose.saving = true;
      try {
        const { data } = await axios.put(`/api/draws/${draw.id}`, changes);
        this.replaceBag(data.bag);
        this.dose.open = false;
        await this.openHistory(data.bag);
        this.notify("Dose updated");
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      } finally {
        this.dose.saving = false;
      }
    },
    async deleteDraw(draw, { quiet = false } = {}) {
      try {
        const { data } = await axios.delete(`/api/draws/${draw.id}`);
        this.replaceBag(data.bag);
        if (this.history.open && this.history.bag?.id === data.bag.id) {
          await this.openHistory(data.bag);
        }
        if (!quiet) this.notify(`Removed ${formatGrams(draw.grams)} dose`);
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      }
    },
    async openHistory(bag) {
      const { data } = await axios.get(`/api/bags/${bag.id}`);
      this.history = { open: true, bag: data };
    },
    openSplit(bag) {
      this.split = {
        open: true,
        bag,
        portions: [{ weight_g: 64 }],
        status: "frozen",
        error: "",
      };
    },
    addPortion() {
      const last = this.split.portions[this.split.portions.length - 1];
      this.split.portions.push({ weight_g: last?.weight_g || 64 });
    },
    async submitSplit() {
      this.split.error = "";
      try {
        await axios.post(`/api/bags/${this.split.bag.id}/split`, {
          portions: this.split.portions.map((p) => ({ weight_g: Number(p.weight_g), status: this.split.status })),
          at: nowLocalDatetime(),
        });
        this.split.open = false;
        await this.refresh();
        this.notify(`Split ${this.split.portions.length} portion${this.split.portions.length === 1 ? "" : "s"} off ${this.split.bag.beverage.name}`);
      } catch (error) {
        this.split.error = error.response?.data?.message || error.message;
      }
    },
    confirmDelete(bag) {
      this.remove = { open: true, bag, packBags: null };
    },
    confirmDeletePack(packBags) {
      this.remove = { open: true, bag: packBags[0], packBags };
    },
    async deleteBag() {
      const { bag, packBags } = this.remove;
      this.remove.open = false;
      try {
        if (packBags) {
          await axios.delete(`/api/packs/${bag.pack.id}/wishlist`);
          await this.refresh();
          this.notify(`Deleted ${bag.pack.name}`);
          return;
        }
        await axios.delete(`/api/bags/${bag.id}`);
        this.bags = this.bags.filter((b) => b.id !== bag.id);
        // A deleted portion gives its weight back to the parent.
        if (bag.parent_bag_id || bag.pack) await this.refresh();
        this.notify(`Deleted ${this.bagTitle(bag)}`);
      } catch (error) {
        this.notify(error.response?.data?.message || error.message, { error: true });
      }
    },
  },
};
</script>

<style scoped>
/* Wrap rather than cut off "reviewed" on a phone. */
.dose-details {
  -webkit-line-clamp: unset;
  display: block;
}
.bag-drop-target {
  opacity: 0.4;
}
.section-heading {
  cursor: pointer;
  user-select: none;
}
</style>
