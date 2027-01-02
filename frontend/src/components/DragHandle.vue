<template>
  <v-btn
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
</template>

<script>
// For a card in the wishlist; the card leaves room for it with pl-9.
export default {
  emits: ["move"],
  methods: {
    async moveByKey(event, where) {
      const handle = event.currentTarget;
      this.$emit("move", where);
      // Moving the card in the page can drop focus; keep it for the next press.
      await this.$nextTick();
      handle.focus();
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
</style>
