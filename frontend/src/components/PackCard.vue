<template>
  <v-card variant="elevated" elevation="2" class="py-3 pr-3" :class="reorderable ? 'pl-9' : 'pl-3'">
    <DragHandle v-if="reorderable" @move="$emit('move', bags[0], $event)" />
    <div class="d-flex align-start">
      <div class="flex-grow-1" style="min-width: 0;">
        <div class="text-caption text-medium-emphasis">Variety pack</div>
        <div class="font-display text-subtitle-1 font-weight-bold" style="line-height: 1.25;">{{ pack.name }}</div>
        <div class="d-flex flex-wrap ga-1 mt-1">
          <v-chip size="x-small" variant="tonal">{{ bags.length }} flavor{{ bags.length === 1 ? "" : "s" }} · {{ count }} in all</v-chip>
          <v-chip v-if="pack.price !== null" size="x-small" variant="tonal">${{ pack.price.toFixed(2) }}</v-chip>
          <v-chip v-if="sharing" size="x-small" variant="tonal" color="primary" prepend-icon="mdi-account-multiple-outline">{{ sharing }}</v-chip>
        </div>
      </div>
      <v-menu location="bottom end">
        <template #activator="{ props }">
          <v-btn v-bind="props" icon size="small" variant="text" aria-label="More actions">
            <v-icon>mdi-dots-vertical</v-icon>
          </v-btn>
        </template>
        <v-list density="compact">
          <template v-if="reorderable">
            <v-list-item prepend-icon="mdi-arrow-collapse-up" title="Move to top" @click="$emit('move', bags[0], 'top')"></v-list-item>
            <v-list-item prepend-icon="mdi-arrow-collapse-down" title="Move to bottom" @click="$emit('move', bags[0], 'bottom')"></v-list-item>
            <v-divider></v-divider>
          </template>
          <v-list-item prepend-icon="mdi-pencil" title="Edit pack" @click="$emit('pack', bags[0])"></v-list-item>
          <v-list-item v-if="bags.every((b) => b.is_mine)" prepend-icon="mdi-trash-can" title="Delete" base-color="error" @click="$emit('delete', bags)"></v-list-item>
        </v-list>
      </v-menu>
    </div>

    <div class="mt-2">
      <div v-for="bag in flavors" :key="bag.id" class="d-flex align-center ga-3 py-1">
        <div class="d-flex align-center ga-3 flex-grow-1 flavor" style="min-width: 0;" @click="$emit('view-beverage', bag.beverage_id)">
          <v-img
            v-if="bag.beverage.has_image"
            :src="`/api/beverages/${bag.beverage_id}/image?v=${bag.beverage.image_version}`"
            width="36"
            height="36"
            class="rounded flex-grow-0 flex-shrink-0"
          ></v-img>
          <div v-else class="d-flex justify-center flex-shrink-0" style="width: 36px;"><v-icon color="cider">mdi-glass-mug-variant</v-icon></div>
          <div style="min-width: 0;">
            <div class="text-body-2">{{ bag.quantity }} × {{ bag.beverage.name }}</div>
            <div v-if="onlyHere(bag)" class="text-caption text-medium-emphasis">Only sold in this pack</div>
          </div>
        </div>
        <v-btn icon size="x-small" variant="text" :aria-label="`Edit ${bag.beverage.name}`" @click="$emit('edit', bag)"><v-icon>mdi-pencil</v-icon></v-btn>
      </div>
    </div>

    <div class="d-flex flex-wrap justify-end ga-2 mt-2">
      <v-btn v-if="url" :href="url" target="_blank" rel="noopener" variant="tonal" color="primary" size="small" prepend-icon="mdi-cart-outline">Buy</v-btn>
      <v-btn variant="flat" color="primary" size="small" prepend-icon="mdi-package-variant-closed" :loading="busy" @click="$emit('purchase', bags)">Purchased</v-btn>
    </div>
  </v-card>
</template>

<script>
import DragHandle from "./DragHandle.vue";
import { sharingLabel } from "../inventory";

// A variety pack on the wishlist: its flavors together, bought in one go.
export default {
  components: { DragHandle },
  props: {
    // The pack's ciders that are on the wishlist.
    bags: { type: Array, required: true },
    busy: { type: Boolean, default: false },
    reorderable: { type: Boolean, default: false },
  },
  emits: ["purchase", "pack", "edit", "delete", "move", "view-beverage"],
  computed: {
    pack() {
      return this.bags[0].pack;
    },
    // In the order they were added.
    flavors() {
      return [...this.bags].sort((a, b) => a.id - b.id);
    },
    count() {
      return this.bags.reduce((sum, b) => sum + (b.quantity || 0), 0);
    },
    url() {
      return this.bags.find((b) => b.url)?.url;
    },
    // Each flavor is shared on its own, so only said when they're all the same.
    sharing() {
      const labels = new Set(this.bags.map(sharingLabel));
      return labels.size === 1 ? [...labels][0] : "Partly shared";
    },
  },
  methods: {
    onlyHere(bag) {
      return bag.beverage.details?.sold_in?.includes(this.pack.name);
    },
  },
};
</script>

<style scoped>
.flavor {
  cursor: pointer;
}
</style>
