<template>
  <v-dialog :model-value="modelValue" max-width="560px" persistent scrollable @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
        <span>{{ isEdit ? config.editTitle : config.addTitle }}</span>
        <v-btn icon size="small" variant="text" aria-label="Close" @click="close">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-card-text>
        <!-- The beverage: fixed when editing, pick existing or create new when adding -->
        <template v-if="isEdit">
          <div class="beverage-panel d-flex align-center ga-3 pa-3 mb-5">
            <v-img v-if="photoUrl" :src="photoUrl" width="56" height="56" class="rounded flex-grow-0 flex-shrink-0"></v-img>
            <div class="flex-grow-1" style="min-width: 0;">
              <div class="text-caption text-medium-emphasis">{{ editedBeverage.brand }}</div>
              <div class="font-weight-bold">{{ editedBeverage.name }}</div>
              <v-btn
                size="small"
                variant="tonal"
                color="primary"
                prepend-icon="mdi-pencil"
                class="mt-2"
                @click="editingBeverage = true"
              >Edit {{ config.beverage }}</v-btn>
              <div class="text-caption text-medium-emphasis mt-1">{{ config.beverageFields }}</div>
            </div>
          </div>
          <div class="font-display font-weight-bold mb-3">{{ config.thisOne }}</div>
          <BeverageEditDialog
            v-model="editingBeverage"
            :beverage-id="bag.beverage_id"
            :brands="brands"
            :names="beverages.map((b) => b.name)"
            @saved="onBeverageSaved"
          />
        </template>
        <template v-else-if="presetBeverage">
          <div class="mb-4">
            <div class="text-caption text-medium-emphasis">{{ typeLabel(type) }}</div>
            <div class="font-weight-bold">{{ beverageTitle(presetBeverage) }}</div>
          </div>
        </template>
        <template v-else>
          <v-btn-toggle v-model="beverageMode" mandatory density="compact" color="primary" variant="outlined" class="mb-3" @update:model-value="rememberMode">
            <v-btn value="existing" size="small">Existing {{ config.beverage }}</v-btn>
            <v-btn value="new" size="small">New {{ config.beverage }}</v-btn>
          </v-btn-toggle>
          <v-btn v-if="type === 'cider'" variant="text" size="small" color="primary" prepend-icon="mdi-package-variant" class="d-flex mb-3 px-1" @click="addPack">Add a whole variety pack</v-btn>
          <v-alert v-if="lookupNote" :type="lookupNote.type" variant="tonal" density="compact" class="mb-3">
            {{ lookupNote.text }}
          </v-alert>
          <v-autocomplete
            v-if="beverageMode === 'existing'"
            v-model="form.beverage_id"
            :items="beverageItems"
            :label="typeLabel(type)"
            :rules="[required]"
            auto-select-first
          ></v-autocomplete>
          <template v-else>
            <!-- Fill everything in from a product page -->
            <div class="d-flex ga-2 align-start">
              <v-text-field
                v-model="lookupUrl"
                label="Product link"
                placeholder="https://…"
                prepend-inner-icon="mdi-link-variant"
                type="url"
                clearable
                :disabled="looking"
                @keyup.enter="lookup()"
              ></v-text-field>
              <v-btn
                color="primary"
                variant="tonal"
                height="48"
                :loading="looking"
                :disabled="!lookupUrl"
                @click="lookup()"
              >Look up</v-btn>
            </div>
            <v-combobox v-model="form.newBrand" :items="brands" :label="config.maker" :rules="[required]"></v-combobox>
            <v-text-field v-model="form.newName" :label="`${typeLabel(type)} name`" :rules="[required]"></v-text-field>
            <DetailField
              v-for="field in detailFields"
              :key="field.key"
              v-model="form.newDetails[field.key]"
              :field="field"
              :hint="detailNote(field, form.newDetails)"
            />
            <v-text-field v-if="!photo" v-model="form.newImageUrl" label="Image URL (optional)" clearable></v-text-field>
            <v-textarea v-model="form.newDescription" label="Description (optional)" rows="2" auto-grow></v-textarea>
          </template>
        </template>

        <div v-if="canSetPhoto" class="d-flex align-center ga-3 mb-4">
          <v-img v-if="photoUrl" :src="photoUrl" width="64" height="64" class="rounded flex-grow-0 flex-shrink-0"></v-img>
          <v-btn
            size="small"
            variant="tonal"
            color="primary"
            prepend-icon="mdi-camera-outline"
            :loading="preparingPhoto"
            @click="$refs.photoInput.click()"
          >{{ photoUrl ? "Change photo" : "Add photo" }}</v-btn>
          <input ref="photoInput" type="file" accept="image/*" hidden aria-label="Photo" @change="onPhoto" />
        </div>

        <v-select
          v-if="!isEdit"
          v-model="form.status"
          :items="startStatusOptions"
          label="Where is it now?"
        ></v-select>
        <template v-if="visibleDateFields.length">
          <div class="text-caption text-medium-emphasis mb-2">
            {{ isEdit ? "When it happened" : "When it happened (leave blank for today)" }}
          </div>
          <div class="date-grid">
            <v-text-field
              v-for="field in visibleDateFields"
              :key="field.key"
              v-model="form[field.key]"
              :label="field.label"
              type="date"
              clearable
            ></v-text-field>
          </div>
        </template>
        <v-btn
          v-if="hiddenDateCount"
          variant="text"
          size="small"
          prepend-icon="mdi-calendar-plus"
          class="mt-n2 mb-2"
          @click="showAllDates = true"
        >More dates</v-btn>

        <v-combobox v-if="showVendor" v-model="form.vendor" :items="vendors" :label="['wishlist', 'cancelled'].includes(currentStatus) ? 'Where to buy' : 'Bought from'" clearable></v-combobox>
        <v-text-field v-model="form.url" label="Product URL" type="url" clearable></v-text-field>

        <template v-if="type === 'cider'">
          <v-select v-model="form.pack" :items="packItems" label="Variety pack"></v-select>
          <div v-if="form.pack === 'new'" class="d-flex ga-3">
            <v-text-field v-model="form.newPackName" label="Pack name" placeholder="Mad Chill Variety Pack" style="flex: 2;"></v-text-field>
            <v-text-field v-model="form.newPackPrice" label="Pack price ($)" type="number" step="0.01" min="0" style="flex: 1;"></v-text-field>
          </div>
          <div v-if="packHint" class="text-caption text-medium-emphasis mt-n3 mb-2">{{ packHint }}</div>
          <v-checkbox
            v-if="inPack"
            :model-value="packExclusive"
            label="Only sold in this pack"
            hint="Leave unticked if you can also buy this flavor on its own."
            persistent-hint
            density="compact"
            color="primary"
            class="mb-4"
            @update:model-value="form.packExclusive = $event"
          ></v-checkbox>
        </template>

        <div v-if="!inPack" class="d-flex ga-3">
          <v-text-field v-model="form.price" :label="type === 'cider' ? 'Total price ($)' : 'List price ($)'" type="number" step="0.01" min="0"></v-text-field>
          <v-text-field
            v-model="form.discount_pct"
            label="% off"
            type="number"
            min="0"
            max="100"
            :placeholder="autoDiscount ? 'Auto' : '0'"
            persistent-placeholder
            class="flex-grow-0"
            style="width: 110px;"
          ></v-text-field>
        </div>
        <div v-if="discountHint && !inPack" class="text-caption text-medium-emphasis mt-n3 mb-4">{{ discountHint }}</div>
        <v-text-field v-if="type === 'coffee'" v-model="form.weight_g" label="Weight (g)" type="number" min="0"></v-text-field>
        <div v-if="variants.length > 1" class="mt-n3 mb-3">
          <div class="text-caption text-medium-emphasis mb-1">{{ type === "coffee" ? "Sizes" : "Options" }} on the product page</div>
          <div class="d-flex flex-wrap ga-1">
            <v-chip
              v-for="(variant, i) in variants"
              :key="i"
              size="small"
              color="coffee"
              :variant="(!variant.weight_g || Number(form.weight_g) === variant.weight_g) && Number(form.price) === variant.price ? 'flat' : 'tonal'"
              @click="chooseVariant(variant)"
            >{{ variantLabel(variant) }}</v-chip>
          </div>
        </div>
        <div v-else-if="type === 'coffee'" class="d-flex flex-wrap ga-1 mt-n3 mb-4">
          <v-chip
            v-for="size in bagSizes"
            :key="size.grams"
            size="small"
            :variant="Number(form.weight_g) === size.grams ? 'flat' : 'tonal'"
            color="coffee"
            @click="form.weight_g = size.grams"
          >{{ size.label }}</v-chip>
        </div>

        <template v-if="type !== 'coffee'">
          <div class="d-flex ga-3">
            <v-text-field v-if="type === 'cider'" v-model="form.quantity" label="How many" type="number" min="1" step="1"></v-text-field>
            <v-text-field
              v-if="type === 'cider' && isEdit && bag.status === 'stocked'"
              v-model="form.quantity_left"
              label="Left"
              type="number"
              min="1"
              step="1"
            ></v-text-field>
            <v-text-field v-model="form.size_ml" :label="type === 'cider' ? 'Size of each (ml)' : 'Bottle size (ml)'" type="number" min="0"></v-text-field>
          </div>
          <div class="d-flex flex-wrap ga-1 mt-n3 mb-4">
            <v-chip
              v-for="ml in config.sizes"
              :key="ml"
              size="small"
              :variant="Number(form.size_ml) === ml ? 'flat' : 'tonal'"
              :color="type"
              @click="form.size_ml = ml"
            >{{ formatSize(ml) }}</v-chip>
          </div>
          <div v-if="type === 'whiskey'" class="d-flex ga-3">
            <v-text-field v-model="form.year" label="Year" type="number" min="0" step="1" style="flex: 1;"></v-text-field>
            <v-text-field v-model="form.batch_number" label="Batch number" style="flex: 2;"></v-text-field>
          </div>
          <!-- A new whiskey's proof is asked for above -->
          <v-text-field
            v-if="type === 'whiskey' && !canSetPhoto"
            v-model="form.proof"
            label="This bottle's proof"
            type="number"
            min="0"
            max="200"
            step="any"
            :hint="proofHint"
            persistent-hint
            clearable
            class="mb-3"
          ></v-text-field>
          <v-select
            v-if="type === 'whiskey' && currentStatus === 'open'"
            v-model="form.fill_pct"
            :items="fillItems"
            label="How full is it?"
          ></v-select>
        </template>

        <template v-if="type === 'coffee'">
        <div class="d-flex ga-3">
          <v-text-field v-model="form.roast_date" label="Roast date" type="date" clearable></v-text-field>
          <v-text-field v-model="form.rest_days" label="Rest (days)" type="number" min="0" class="flex-grow-0" style="width: 120px;"></v-text-field>
        </div>
        <div class="d-flex flex-wrap ga-1 mt-n3 mb-4">
          <v-chip
            v-for="days in restPresets"
            :key="days"
            size="small"
            :variant="Number(form.rest_days) === days ? 'flat' : 'tonal'"
            color="coffee"
            @click="form.rest_days = days"
          >{{ days }}d</v-chip>
        </div>
        <div v-if="restHint" class="text-caption text-medium-emphasis mt-n2 mb-4">{{ restHint }}</div>
        </template>

        <v-textarea v-model="form.notes" label="Notes" rows="2" auto-grow clearable></v-textarea>

        <!-- Only the owner decides who an entry is shared with. -->
        <template v-if="partners.length && form.shared_with">
          <div class="text-caption text-medium-emphasis mb-1">Share with</div>
          <div class="d-flex flex-wrap ga-1 mb-1">
            <v-chip
              v-for="person in partners"
              :key="person.id"
              :variant="form.shared_with.includes(person.id) ? 'flat' : 'tonal'"
              color="primary"
              :prepend-icon="form.shared_with.includes(person.id) ? 'mdi-check' : 'mdi-account-outline'"
              role="checkbox"
              :aria-checked="form.shared_with.includes(person.id)"
              @click="toggleShare(person.id)"
            >{{ person.name }}</v-chip>
          </div>
          <div class="text-caption text-medium-emphasis mb-3">{{ sharingHint }}</div>
        </template>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-2">{{ error }}</v-alert>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="close">Cancel</v-btn>
        <v-btn color="primary" variant="flat" :loading="saving" @click="save">{{ isEdit ? "Save" : config.add }}</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import axios from "@/axios";
import BeverageEditDialog from "./BeverageEditDialog.vue";
import DetailField from "./DetailField.vue";
import { BEVERAGE_TYPES, abvToProof, detailNote, detailsFromForm, detailsToForm, proofToAbv, typeLabel } from "../beverageTypes";
import { BEVERAGE_PHOTO_SIDE, shrinkPhoto } from "../photo";
import { BAG_SIZES, FILL_LEVELS, INVENTORY_TYPES, REST_DAY_PRESETS, fillLabel, formatSize, matchVendorDiscount, nameList, statusInfo } from "../inventory";

// Dates each status implies the bag has been through (the rest — e.g. a
// frozen-then-thawed open bag — are behind "Other dates").
const STATUS_DATES = {
  wishlist: [],
  ordered: ["ordered_at"],
  resting: ["ordered_at", "received_at"],
  frozen: ["ordered_at", "received_at", "frozen_at"],
  stocked: ["ordered_at", "received_at"],
  open: ["ordered_at", "received_at", "opened_at"],
  finished: ["ordered_at", "received_at", "opened_at", "finished_at"],
  cancelled: ["ordered_at"],
};

const TIMESTAMP_FIELDS = [
  { key: "ordered_at", label: "Ordered" },
  { key: "received_at", label: "Received" },
  { key: "frozen_at", label: "Frozen" },
  { key: "thawed_at", label: "Thawed" },
  { key: "opened_at", label: "Opened" },
  { key: "finished_at", label: "Finished" },
];

// The last of existing/new the user picked, for each beverage type.
const modeKey = (type) => `cask-and-cup:add-mode:${type}`;

const BAG_FIELDS = ["vendor", "url", "price", "discount_pct", "notes"];
const TYPE_FIELDS = {
  coffee: ["weight_g", "roast_date", "rest_days"],
  cider: ["size_ml", "quantity", "quantity_left"],
  whiskey: ["size_ml", "year", "batch_number", "fill_pct"],
};

function emptyForm() {
  return {
    beverage_id: null,
    newBrand: "",
    newName: "",
    newDetails: {},
    newImageUrl: "",
    newDescription: "",
    status: "wishlist",
    vendor: "",
    url: "",
    price: "",
    discount_pct: "",
    weight_g: "",
    roast_date: "",
    rest_days: "",
    size_ml: "",
    year: "",
    batch_number: "",
    proof: "",
    quantity: 1,
    quantity_left: "",
    // A variety pack's id, "none" or "new".
    pack: "none",
    newPackName: "",
    newPackPrice: "",
    // Whether the cider is only sold in that pack; null until changed here.
    packExclusive: null,
    fill_pct: 100,
    notes: "",
    // Ids of the people it's shared with; null until loaded, and when it's
    // someone else's entry.
    shared_with: null,
    ...Object.fromEntries(TIMESTAMP_FIELDS.map(({ key }) => [key, ""])),
  };
}

export default {
  components: { BeverageEditDialog, DetailField },
  props: {
    modelValue: { type: Boolean, default: false },
    // Beverage type this is an inventory entry for.
    type: { type: String, default: "coffee" },
    // Bag being edited; null to add a new one.
    bag: { type: Object, default: null },
    // Beverage to add a bag of (e.g. from its detail page).
    presetBeverage: { type: Object, default: null },
    beverages: { type: Array, default: () => [] },
    vendors: { type: Array, default: () => [] },
    // Values to start the form with.
    prefill: { type: Object, default: null },
    // Look up a product page as soon as the dialog opens: { url, page? }, where
    // `page` is product data a bookmarklet collected in the user's browser.
    autoLookup: { type: Object, default: null },
  },
  emits: ["update:modelValue", "saved", "beverage-saved", "add-pack"],
  data() {
    return {
      form: emptyForm(),
      beverageMode: "existing",
      saving: false,
      error: "",
      // Set once a new beverage is created, so retrying after a failed bag save
      // doesn't create the beverage twice.
      createdBeverageId: null,
      imageWarning: false,
      // A photo picked on this device: { blob, url }.
      photo: null,
      editingBeverage: false,
      updatedBeverage: null,
      preparingPhoto: false,
      lookupUrl: "",
      looking: false,
      lookupNote: null,
      variants: [],
      vendorDiscounts: [],
      // People the user shares inventory with (Settings).
      partners: [],
      // Variety packs of cider already in the inventory.
      packs: [],
      showAllDates: false,
      bagSizes: BAG_SIZES,
      restPresets: REST_DAY_PRESETS,
    };
  },
  computed: {
    config() {
      return INVENTORY_TYPES[this.type];
    },
    typeDates() {
      return TIMESTAMP_FIELDS.filter(({ key }) => this.config.dates.includes(key))
        .map(({ key, label }) => ({ key, label: this.config.dateLabels?.[key] || label }));
    },
    startStatusOptions() {
      return [...(this.config.startStatuses || this.config.activeStatuses)].reverse().map((value) => ({ value, title: statusInfo(value, this.type).label }));
    },
    fillItems() {
      return FILL_LEVELS.map(({ pct, label }) => ({ value: pct, title: label }));
    },
    sharingHint() {
      const chosen = this.partners.filter((p) => this.form.shared_with?.includes(p.id));
      return chosen.length ? `${nameList(chosen)} can see, use and edit it too.` : "Only you will see it.";
    },
    inPack() {
      return this.type === "cider" && this.form.pack !== "none";
    },
    packItems() {
      const packs = this.packs.filter((p) => p.active || p.id === this.bag?.pack?.id);
      return [
        { value: "none", title: "Not from a variety pack" },
        ...packs.map((p) => ({ value: p.id, title: p.name })),
        { value: "new", title: "New variety pack…" },
      ];
    },
    packExclusive() {
      if (this.form.packExclusive !== null) return this.form.packExclusive;
      const pack = this.packs.find((p) => p.id === this.form.pack);
      const existing = this.beverageMode === "existing" && this.beverages.find((b) => b.id === this.form.beverage_id);
      const cider = this.isEdit ? this.editedBeverage : this.presetBeverage || existing;
      return Boolean(pack && cider?.details?.sold_in?.includes(pack.name));
    },
    packHint() {
      if (this.form.pack === "new") return "The price covers the whole pack. Add its other flavors to the same pack.";
      const pack = this.packs.find((p) => p.id === this.form.pack);
      if (!pack) return "";
      return pack.price === null ? "The pack has no price yet." : `Priced as a pack: $${pack.price.toFixed(2)} in all.`;
    },
    isEdit() {
      return !!this.bag;
    },
    proofHint() {
      if (this.form.proof) return `${Math.round(proofToAbv(this.form.proof) * 100) / 100}% ABV`;
      const usual = abvToProof((this.isEdit ? this.editedBeverage : this.presetBeverage)?.details?.abv);
      return usual ? `Only if it differs from the whiskey's usual ${usual}` : "Only if it differs from the whiskey's usual proof";
    },
    // As it is now, including changes made from this form.
    editedBeverage() {
      return this.updatedBeverage || this.bag.beverage;
    },
    canSetPhoto() {
      return !this.isEdit && !this.presetBeverage && this.beverageMode === "new";
    },
    photoUrl() {
      if (this.photo) return this.photo.url;
      if (!this.isEdit) return this.form.newImageUrl || "";
      const { has_image, image_version } = this.editedBeverage;
      return has_image ? `/api/beverages/${this.bag.beverage_id}/image?v=${image_version}` : "";
    },
    beverageItems() {
      return this.beverages
        .map((c) => ({ value: c.id, title: this.beverageTitle(c) }))
        .sort((a, b) => a.title.localeCompare(b.title));
    },
    brands() {
      return [...new Set(this.beverages.map((c) => c.brand))].sort();
    },
    detailFields() {
      // Which pack it's only sold in is asked along with the pack.
      return BEVERAGE_TYPES[this.type].detailFields.filter((f) => !f.suggestPacks);
    },
    // Whiskey on the wishlist hasn't been bought from anywhere yet.
    showVendor() {
      return this.type !== "whiskey" || this.currentStatus !== "wishlist";
    },
    currentStatus() {
      return this.isEdit ? this.bag.status : this.form.status;
    },
    visibleDateFields() {
      let implied = STATUS_DATES[this.currentStatus] || [];
      // A new bag that's already in the house rarely needs its order date.
      if (!this.isEdit && this.currentStatus !== "ordered") implied = implied.filter((key) => key !== "ordered_at");
      return this.typeDates.filter(({ key }) => {
        if (this.showAllDates || implied.includes(key)) return true;
        return Boolean(this.isEdit && this.bag[key]);
      });
    },
    hiddenDateCount() {
      if (this.currentStatus === "wishlist") return 0;
      return this.typeDates.length - this.visibleDateFields.length;
    },
    restHint() {
      const roast = this.form.roast_date;
      if (!roast) return this.form.rest_days !== "" ? "Days to rest after roasting before opening" : "";
      const day = 86400000;
      const roastMs = new Date(`${roast}T00:00`).getTime();
      const parts = [];
      const rest = Number(this.form.rest_days);
      if (this.form.rest_days !== "" && rest >= 0) {
        const ready = new Date(roastMs + rest * day);
        parts.push(`Ready to open ${ready.toLocaleDateString(undefined, { month: "short", day: "numeric" })}`);
      }
      const restedUntil = (key) => {
        const value = this.form[key];
        return value ? Math.round((new Date(`${value.slice(0, 10)}T00:00`).getTime() - roastMs) / day) : null;
      };
      const frozen = restedUntil("frozen_at");
      const opened = restedUntil("opened_at");
      if (frozen !== null) parts.push(`frozen ${frozen}d off roast`);
      if (opened !== null) parts.push(`opened ${opened}d off roast`);
      return parts.join(" · ");
    },
    autoDiscount() {
      // A bag already bought keeps whatever discount it was saved with.
      if (this.isEdit && this.bag.status !== "wishlist") return null;
      return matchVendorDiscount(this.vendorDiscounts, { url: this.form.url, vendor: this.showVendor || this.isEdit ? this.form.vendor : "" });
    },
    discountHint() {
      const price = Number(this.form.price);
      const explicit = this.form.discount_pct !== "" && this.form.discount_pct !== null;
      const pct = explicit ? Number(this.form.discount_pct) : this.autoDiscount?.percent;
      if (!pct) return "";
      const paid = price > 0 ? ` · you pay $${(price * (1 - pct / 100)).toFixed(2)}` : "";
      if (explicit) return `${pct}% off${paid}`;
      const status = this.isEdit ? this.bag.status : this.form.status;
      const when = status === "wishlist" ? "while it's switched on in Settings" : "and is saved with this bag";
      return `${pct}% ${this.autoDiscount.vendor} discount applies automatically ${when}${paid}`;
    },
  },
  watch: {
    modelValue(open) {
      if (open) this.reset();
    },
  },
  mounted() {
    // Created already open (e.g. a bookmarklet import on page load).
    if (this.modelValue) this.reset();
  },
  methods: {
    detailNote,
    typeLabel,
    formatSize,
    // New entries start out shared with whoever the user shares with by default.
    async loadSharing() {
      const { form, bag } = this;
      try {
        const { data } = await axios.get("/api/sharing");
        const links = data.links.filter((l) => l.status === "accepted");
        this.partners = links.map((l) => l.person);
        if (bag && !bag.is_mine) return;
        form.shared_with = bag
          ? bag.shared_with.map((p) => p.id)
          : links.filter((l) => l.share_by_default).map((l) => l.person.id);
      } catch (e) {
        this.partners = []; // left out when saving, so the server decides
      }
    },
    async loadPacks() {
      if (this.type !== "cider") return;
      try {
        ({ data: this.packs } = await axios.get("/api/packs"));
      } catch (e) {
        // Still has the one it's in, set when the form opened.
      }
    },
    toggleShare(id) {
      const { shared_with: ids } = this.form;
      this.form.shared_with = ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
    },
    rememberedMode() {
      try {
        return localStorage.getItem(modeKey(this.type)) === "new" ? "new" : "existing";
      } catch (e) {
        return "existing"; // storage blocked
      }
    },
    // Only for taps on the toggle: a lookup can switch it too.
    rememberMode(mode) {
      try {
        localStorage.setItem(modeKey(this.type), mode);
      } catch (e) {
        // Not remembered, but still usable.
      }
    },
    required(v) {
      return (v !== null && v !== undefined && String(v).trim() !== "") || "Required";
    },
    beverageTitle(b) {
      return b ? `${b.brand} — ${b.name}` : "";
    },
    // Anything typed for this bag so far stays as it is.
    async onBeverageSaved() {
      this.$emit("beverage-saved");
      try {
        const { data } = await axios.get(`/api/bags/${this.bag.id}`);
        this.updatedBeverage = data.beverage;
      } catch (e) {
        // The list shows the change even if this form can't.
      }
    },
    async onPhoto(event) {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (!file) return;
      this.preparingPhoto = true;
      const blob = await shrinkPhoto(file, BEVERAGE_PHOTO_SIDE);
      this.clearPhoto();
      this.photo = { blob, url: URL.createObjectURL(blob) };
      this.preparingPhoto = false;
    },
    clearPhoto() {
      if (this.photo) URL.revokeObjectURL(this.photo.url);
      this.photo = null;
    },
    async uploadPhoto(beverageId) {
      const body = new FormData();
      body.append("image", this.photo.blob, "photo.jpg");
      await axios.put(`/api/beverages/${beverageId}/image`, body, { headers: { "Content-Type": "multipart/form-data" } });
      this.clearPhoto();
    },
    async loadVendorDiscounts() {
      try {
        const { data } = await axios.get("/api/vendor-discounts");
        this.vendorDiscounts = data;
      } catch (e) {
        this.vendorDiscounts = [];
      }
    },
    reset() {
      this.loadVendorDiscounts();
      this.error = "";
      this.saving = false;
      this.createdBeverageId = null;
      this.imageWarning = false;
      this.clearPhoto();
      this.updatedBeverage = null;
      this.lookupUrl = "";
      this.lookupNote = null;
      this.variants = [];
      this.showAllDates = false;
      this.form = emptyForm();
      this.beverageMode = this.beverages.length ? this.rememberedMode() : "new";
      if (this.bag) {
        for (const key of [...BAG_FIELDS, ...TYPE_FIELDS[this.type]]) {
          this.form[key] = this.bag[key] ?? "";
        }
        if (this.type === "whiskey") {
          this.form.proof = abvToProof(this.bag.abv);
          this.form.fill_pct = FILL_LEVELS.find((l) => l.label === fillLabel(this.bag.fill_pct ?? 100)).pct;
        }
        for (const { key } of TIMESTAMP_FIELDS) {
          this.form[key] = this.bag[key] ? this.bag[key].slice(0, 10) : "";
        }
      }
      this.packs = this.bag?.pack ? [this.bag.pack] : [];
      if (this.bag?.pack) this.form.pack = this.bag.pack.id;
      this.loadPacks();
      this.loadSharing();
      if (this.prefill) this.applyPrefill(this.prefill);
      if (this.autoLookup && !this.bag) {
        this.beverageMode = "new";
        this.lookupUrl = this.autoLookup.url || "";
        this.lookup(this.autoLookup.page);
      }
    },
    variantLabel(variant) {
      const parts = [];
      if (variant.weight_g) parts.push(variant.title && /oz|lb|g\b|kg/i.test(variant.title) ? variant.title : `${variant.weight_g}g`);
      else if (variant.title) parts.push(variant.title);
      if (variant.price !== null && variant.price !== undefined) parts.push(`$${variant.price.toFixed(2)}`);
      return parts.join(" · ");
    },
    chooseVariant(variant) {
      if (variant.weight_g) this.form.weight_g = variant.weight_g;
      if (variant.price !== null && variant.price !== undefined) this.form.price = variant.price;
    },
    async lookup(page = null) {
      if (!this.lookupUrl && !page) return;
      this.looking = true;
      this.lookupNote = null;
      try {
        const { data } = await axios.post("/api/scrape", { url: this.lookupUrl, type: this.type, ...(page ? { page } : {}) });
        const bev = data.beverage || {};
        const prefill = { ...data.bag };
        if (data.match && !this.presetBeverage) {
          prefill.beverage_id = data.match.beverage_id;
        } else if (!this.presetBeverage) {
          Object.assign(prefill, {
            brand: bev.brand,
            name: bev.name,
            details: bev.details,
            image_url: bev.image_url,
            description: bev.description,
          });
        }
        this.applyPrefill(prefill);
        this.variants = data.variants || [];
        if (data.blocked) {
          this.lookupNote = { type: "warning", text: data.message };
        } else if (data.match && !this.presetBeverage) {
          this.lookupNote = { type: "info", text: `Looks like a reorder of ${data.match.brand} — ${data.match.name}.` };
        } else if (!bev.name) {
          this.lookupNote = { type: "warning", text: "Couldn't find product details on that page. Fill in what you can below." };
        } else {
          const found = Object.keys(bev.details || {}).length;
          this.lookupNote = { type: "success", text: `Found ${bev.name}${found ? ` and ${found} detail${found === 1 ? "" : "s"}` : ""}. Check everything below.` };
        }
      } catch (error) {
        this.lookupNote = { type: "error", text: error.response?.data?.message || error.message };
      } finally {
        this.looking = false;
      }
    },
    // Merge suggested values (e.g. from a scraped product page) into the form.
    applyPrefill(prefill) {
      const { beverage_id, brand, name, details, image_url, description, ...bagFields } = prefill;
      if (beverage_id) {
        this.beverageMode = "existing";
        this.form.beverage_id = beverage_id;
      } else if (brand || name) {
        this.beverageMode = "new";
        this.form.newBrand = brand || this.form.newBrand;
        this.form.newName = name || this.form.newName;
        this.form.newDetails = { ...this.form.newDetails, ...detailsToForm(this.type, details) };
        this.form.newImageUrl = image_url || this.form.newImageUrl;
        this.form.newDescription = description || this.form.newDescription;
      }
      for (const [key, value] of Object.entries(bagFields)) {
        if (key in this.form && value !== null && value !== undefined && value !== "") {
          this.form[key] = value;
        }
      }
    },
    addPack() {
      this.close();
      this.$emit("add-pack");
    },
    close() {
      this.$emit("update:modelValue", false);
    },
    async createBeverage() {
      const data = new FormData();
      data.append("type", this.type);
      data.append("brand", this.form.newBrand.trim());
      data.append("name", this.form.newName.trim());
      data.append("description", this.form.newDescription || "");
      for (const [key, value] of Object.entries(detailsFromForm(this.type, this.form.newDetails))) {
        if (value !== null && value !== undefined && value !== "") data.append(key, value);
      }
      const post = (body) => axios.post("/api/beverages", body, { headers: { "Content-Type": "multipart/form-data" } });
      if (this.form.newImageUrl && !this.photo) {
        const withImage = new FormData();
        for (const [key, value] of data.entries()) withImage.append(key, value);
        withImage.append("image_url", this.form.newImageUrl);
        try {
          const { data: created } = await post(withImage);
          return created.id;
        } catch (error) {
          // The image host may refuse us; save the beverage without its picture.
          if (!String(error.response?.data?.message || "").startsWith("Failed to fetch image")) throw error;
          this.imageWarning = true;
        }
      }
      const { data: created } = await post(data);
      return created.id;
    },
    bagPayload() {
      const payload = {};
      for (const key of [...BAG_FIELDS, ...TYPE_FIELDS[this.type]]) {
        payload[key] = this.form[key] === "" ? null : this.form[key];
      }
      // How many are left follows how many there are, unless it was changed.
      if (this.isEdit && Number(this.form.quantity_left) === this.bag.quantity_left) delete payload.quantity_left;
      if (this.type === "cider") {
        if (this.form.pack === "new") payload.new_pack = { name: this.form.newPackName, price: this.form.newPackPrice || null };
        else payload.pack_id = this.form.pack === "none" ? null : this.form.pack;
        if (this.inPack && this.form.packExclusive !== null) payload.pack_exclusive = this.form.packExclusive;
      }
      if (this.currentStatus !== "open") delete payload.fill_pct;
      if (this.type === "whiskey") payload.abv = this.canSetPhoto ? null : proofToAbv(this.form.proof);
      if (!this.showVendor) delete payload.vendor;
      if (this.form.shared_with) payload.shared_with = this.form.shared_with;
      for (const { key } of TIMESTAMP_FIELDS) {
        const value = this.form[key] || null;
        if (this.isEdit) {
          payload[key] = value;
        } else if (value && this.visibleDateFields.some((f) => f.key === key)) {
          payload[key] = value;
        }
      }
      return payload;
    },
    async save() {
      this.error = "";
      if (!this.isEdit && !this.presetBeverage) {
        if (this.beverageMode === "existing" && !this.form.beverage_id) {
          this.error = `Pick a ${this.config.beverage}, or switch to New ${this.config.beverage}.`;
          return;
        }
        if (this.beverageMode === "new" && (!this.form.newBrand?.trim() || !this.form.newName?.trim())) {
          this.error = `A new ${this.config.beverage} needs a ${this.config.maker.toLowerCase()} and a name.`;
          return;
        }
      }
      if (this.type === "cider" && this.form.pack === "new" && !this.form.newPackName?.trim()) {
        this.error = "Give the variety pack a name.";
        return;
      }
      this.saving = true;
      try {
        let saved;
        if (this.isEdit) {
          ({ data: saved } = await axios.put(`/api/bags/${this.bag.id}`, this.bagPayload()));
        } else {
          let beverageId = this.presetBeverage?.id || this.form.beverage_id;
          if (!this.presetBeverage && this.beverageMode === "new") {
            this.createdBeverageId = this.createdBeverageId || (await this.createBeverage());
            beverageId = this.createdBeverageId;
            if (this.photo) await this.uploadPhoto(beverageId);
          }
          ({ data: saved } = await axios.post("/api/bags", {
            beverage_id: beverageId,
            status: this.form.status,
            ...this.bagPayload(),
          }));
        }
        this.$emit("saved", saved, { imageSkipped: this.imageWarning });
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

<style scoped>
.beverage-panel {
  background: rgba(var(--v-theme-primary), 0.06);
  border-radius: 8px;
}
.date-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  column-gap: 12px;
}
</style>
