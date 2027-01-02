<template>
  <v-dialog :model-value="modelValue" max-width="520px" scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card v-if="bag">
      <v-card-title class="font-display text-h6 font-weight-bold">{{ bag.pack ? "Variety Pack" : "Group as a Variety Pack" }}</v-card-title>
      <v-card-text>
        <v-text-field v-model="form.name" label="Pack name" placeholder="Mad Chill Variety Pack"></v-text-field>
        <v-text-field v-model="form.price" label="Price for the whole pack ($)" type="number" step="0.01" min="0"></v-text-field>
        <v-autocomplete
          v-model="form.bag_ids"
          v-model:search="search"
          :items="items"
          label="Flavors in this pack"
          multiple
          variant="outlined"
          chips
          closable-chips
          @update:model-value="search = ''"
        >
          <template #item="{ props, item }">
            <v-list-item v-bind="props" :subtitle="item.raw.subtitle">
              <template #prepend="{ isSelected }">
                <v-checkbox-btn :model-value="isSelected" tabindex="-1"></v-checkbox-btn>
              </template>
            </v-list-item>
          </template>
        </v-autocomplete>
        <div class="text-body-2 text-medium-emphasis">{{ summary }}</div>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-3">{{ error }}</v-alert>
      </v-card-text>
      <v-card-actions>
        <v-btn v-if="bag.pack" variant="text" :disabled="saving" @click="ungroup">Ungroup</v-btn>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="close">Cancel</v-btn>
        <v-btn color="primary" variant="flat" :loading="saving" @click="save">Save</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import { formatShortDate, packLabel, statusInfo } from "../inventory";

// The name, one price and flavors of a variety pack of cider. Each flavor stays
// its own inventory entry.
export default {
  props: {
    modelValue: { type: Boolean, default: false },
    // The cider it was opened from: shows its pack, or starts a new one.
    bag: { type: Object, default: null },
    bags: { type: Array, default: () => [] },
  },
  emits: ["update:modelValue", "saved"],
  data() {
    return { form: { name: "", price: "", bag_ids: [] }, search: "", saving: false, error: "" };
  },
  computed: {
    items() {
      return this.bags
        .filter((b) => b.status !== "cancelled" || b.pack?.id === this.bag.pack?.id)
        .map((b) => ({
          value: b.id,
          title: `${b.beverage.brand} — ${b.beverage.name}`,
          // Tells apart two entries of the same cider.
          subtitle: [
            packLabel(b) || "1",
            statusInfo(b.status, "cider").label,
            formatShortDate(b.received_at),
            b.pack && b.pack.id !== this.bag.pack?.id && `now in ${b.pack.name}`,
          ].filter(Boolean).join(" · "),
        }))
        .sort((a, b) => a.title.localeCompare(b.title));
    },
    summary() {
      const count = this.bags.filter((b) => this.form.bag_ids.includes(b.id)).reduce((sum, b) => sum + (b.quantity || 0), 0);
      const price = Number(this.form.price);
      const each = price > 0 && count ? ` · $${(price / count).toFixed(2)} each` : "";
      return `${count} in the pack${each}`;
    },
  },
  watch: {
    modelValue(open) {
      if (!open) return;
      const { pack } = this.bag;
      this.error = "";
      this.search = "";
      this.form = {
        name: pack?.name || "",
        price: pack?.price ?? "",
        bag_ids: pack ? this.bags.filter((b) => b.pack?.id === pack.id).map((b) => b.id) : [this.bag.id],
      };
    },
  },
  methods: {
    close() {
      this.$emit("update:modelValue", false);
    },
    async send(request, text) {
      this.saving = true;
      this.error = "";
      try {
        await request();
        this.$emit("saved", text);
        this.close();
      } catch (error) {
        this.error = error.response?.data?.message || error.message;
      } finally {
        this.saving = false;
      }
    },
    save() {
      const { name, price, bag_ids } = this.form;
      const body = { name, price: price === "" ? null : price, bag_ids };
      const { pack } = this.bag;
      return this.send(() => (pack ? axios.put(`/api/packs/${pack.id}`, body) : axios.post("/api/packs", body)), `Saved ${name}`);
    },
    ungroup() {
      const { pack } = this.bag;
      return this.send(() => axios.delete(`/api/packs/${pack.id}`), `Ungrouped ${pack.name}. Its ciders are still in your inventory.`);
    },
  },
};
</script>
