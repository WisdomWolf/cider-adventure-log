<template>
    <v-container>
      <v-btn @click="$emit('go-back')" color="primary" class="mb-4">Back</v-btn>
      <v-card>
        <v-img
          v-if="beverage.image"
          :src="'data:image/jpeg;base64,' + beverage.image"
          height="200px"
        ></v-img>
        <v-img
          v-else
          height="200px"
          contain
        >
          <img src="@/assets/cider-can.png" alt="Beverage" style="width: 100%; height: 100%; object-fit: contain;" />
        </v-img>
        <v-card-title class="d-flex align-center flex-wrap ga-2 py-4">
          <span class="font-display text-h5 font-weight-bold" style="white-space: normal;">{{ beverage.brand }} — {{ beverage.name }}</span>
          <v-chip size="small" :color="beverage.type" variant="flat" class="font-mono text-uppercase" style="letter-spacing: 0.04em; font-size: 0.68rem;">
            {{ typeLabel(beverage.type) }}
          </v-chip>
          <v-spacer></v-spacer>
          <v-btn icon variant="text" @click="showEditDialog = true">
            <v-icon>mdi-pencil</v-icon>
          </v-btn>
        </v-card-title>
        <v-card-text>
          <p v-if="beverage.description" class="text-body-1">{{ beverage.description }}</p>
          <div v-if="visibleDetailFields.length" class="mb-3">
            <div v-for="field in visibleDetailFields" :key="field.key" class="text-body-2">
              <span class="text-medium-emphasis">{{ field.label }}:</span>
              <span class="font-mono font-weight-bold" style="white-space: pre-line;">{{ formDetails[field.key] }}</span>
              <span v-if="field.note" class="text-medium-emphasis"> ({{ detailNote(field, formDetails) }})</span>
            </div>
          </div>
          <v-rating
            v-model="beverage.average_rating"
            readonly
            color="glow"
          ></v-rating>
        </v-card-text>
      </v-card>
      <v-chip-group
        v-model="selectedBarcodes"
        multiple
        column
      >
        <v-chip closable
                v-for="(barcode, index) in beverage.barcodes"
                :key="index"
                close
                @click:close="deleteBarcode(barcode)"
        >
                {{ barcode.code }}
        </v-chip>
      </v-chip-group>

        <v-text-field
        v-model="newBarcode"
        label="Add Barcode"
        variant="outlined"
        density="compact"
        @keyup.enter="addBarcode"
        >
          <template #append-inner>
            <v-btn
              v-if="newBarcode.length >= 6"
              icon="mdi-plus"
              size="x-small"
              color="primary"
              variant="tonal"
              @click="addBarcode"
            ></v-btn>
          </template>
        </v-text-field>

      <template v-if="inventory">
        <div class="d-flex align-center mt-4 mb-2">
          <p class="font-display text-h6 font-weight-bold">{{ inventory.heading }}</p>
          <v-spacer></v-spacer>
          <v-btn size="small" variant="tonal" color="primary" prepend-icon="mdi-plus" @click="showBagDialog = true">{{ inventory.add }}</v-btn>
        </div>
        <div v-if="!(beverage.bags || []).length" class="text-body-2 text-medium-emphasis mb-2">
          Not in your inventory yet.
        </div>
        <v-list v-else density="compact" class="rounded-lg mb-2" bg-color="surface">
          <v-list-item v-for="bag in beverage.bags" :key="bag.id" :prepend-icon="bagStatusIcon(bag.status)">
            <v-list-item-title>
              {{ bagStatusLabel(bag.status) }}<template v-if="bag.parent_bag_id"> · portion</template><template v-if="bag.vendor"> · {{ bag.vendor }}</template><template v-if="!bag.is_mine"> · from {{ bag.owner?.name }}</template>
            </v-list-item-title>
            <v-list-item-subtitle class="font-mono">
              <template v-if="bag.roast_date">Roasted {{ formatShortDate(bag.roast_date) }}</template>
              <template v-if="bag.remaining_g !== null && ['resting', 'frozen', 'open'].includes(bag.status)"> · {{ formatGrams(bag.remaining_g) }} left</template>
              <template v-if="stockLine(bag)">{{ stockLine(bag) }}</template>
              <template v-if="bag.price"> · ${{ bag.price.toFixed(2) }}</template>
            </v-list-item-subtitle>
          </v-list-item>
        </v-list>
      </template>

      <p class="font-display text-h6 font-weight-bold mt-4 mb-2">Ratings</p>
      <div class="d-flex flex-column ga-3 mb-4">
        <v-card
          v-for="rating in beverage.ratings"
          :key="rating.id"
          variant="elevated"
          elevation="2"
          class="pa-3 clickable-row"
          @click="openRatingView(rating)"
        >
          <div class="d-flex align-center flex-wrap ga-2">
            <v-rating
              v-model="rating.score"
              readonly
              density="compact"
              color="glow"
            ></v-rating>
            <span class="text-caption text-medium-emphasis">
              {{ rating.taster }}<template v-if="rating.created_at"> &middot; {{ formatDate(rating.created_at) }}</template>
            </span>
          </div>
          <p v-if="rating.comment" class="text-body-2 mt-1" style="white-space: normal;">{{ rating.comment }}</p>
          <div v-if="cupContext(rating)" class="text-caption text-medium-emphasis font-mono">{{ cupContext(rating) }}</div>
          <div v-if="rating.attributes" class="text-caption text-medium-emphasis font-mono">
            <span v-for="field in ratingAttributeFields" :key="field.key">
              <template v-if="rating.attributes[field.key]">
                {{ field.label }}: {{ rating.attributes[field.key] }}&nbsp;&nbsp;
              </template>
            </span>
          </div>
        </v-card>
      </div>

      <!-- Button to open the Add Rating dialog -->
      <v-btn color="primary" class="font-weight-bold" @click="openAddRating">Add Rating</v-btn>

      <!-- View/Add/Edit Rating Dialog -->
      <v-dialog v-model="showRatingDialog" max-width="500px" :persistent="isEditingRating">
        <v-card>
          <v-card-title class="d-flex align-center justify-space-between font-display text-h6 font-weight-bold">
            <span>{{ ratingDialogTitle }}</span>
            <v-btn icon size="small" variant="text" @click="closeRatingDialog">
              <v-icon>mdi-close</v-icon>
            </v-btn>
          </v-card-title>
          <v-card-text>
            <v-form v-if="isEditingRating" ref="ratingForm" v-model="valid">
              <v-rating
                v-model="newRating.score"
                color="glow"
                label="Rating Score"
                required
              ></v-rating>
              <v-text-field
                v-model="newRating.created_at"
                label="Date &amp; Time"
                type="datetime-local"
              ></v-text-field>
              <v-textarea
                v-model="newRating.comment"
                label="Comment"
                rows="3"
                clearable
              ></v-textarea>
              <v-text-field
                v-for="field in ratingAttributeFields"
                :key="field.key"
                v-model="newRating.attributes[field.key]"
                :label="field.label"
                :type="fieldInputType(field)"
                clearable
              ></v-text-field>
              <v-text-field
                v-if="viewedRating && viewedRating.draw_id"
                v-model="newRating.draw_grams"
                label="Dose (g)"
                type="number"
                min="0"
                step="0.1"
              ></v-text-field>
              <v-text-field
                v-if="viewedRating && !viewedRating.draw_id && beverage.type === 'coffee'"
                v-model="newRating.consumption_location"
                label="Where"
                clearable
              ></v-text-field>
            </v-form>
            <div v-else>
              <div class="d-flex align-center flex-wrap ga-2 mb-2">
                <v-rating
                  :model-value="newRating.score"
                  readonly
                  density="compact"
                  color="glow"
                ></v-rating>
                <span class="text-caption text-medium-emphasis">
                  {{ newRating.taster }}<template v-if="newRating.created_at"> &middot; {{ formatDate(newRating.created_at) }}</template>
                </span>
              </div>
              <p v-if="newRating.comment" class="text-body-2" style="white-space: normal;">{{ newRating.comment }}</p>
              <div v-if="viewedRating && cupContext(viewedRating)" class="text-caption text-medium-emphasis font-mono">{{ cupContext(viewedRating) }}</div>
              <div class="text-caption text-medium-emphasis font-mono">
                <span v-for="field in ratingAttributeFields" :key="field.key">
                  <template v-if="newRating.attributes[field.key]">
                    {{ field.label }}: {{ newRating.attributes[field.key] }}&nbsp;&nbsp;
                  </template>
                </span>
              </div>
            </div>
          </v-card-text>
          <v-card-actions>
            <template v-if="isEditingRating">
              <v-btn v-if="editingRatingId" color="error" variant="text" @click="confirmDeleteFromEdit">Delete</v-btn>
              <v-spacer></v-spacer>
              <v-btn variant="text" @click="closeRatingDialog">Cancel</v-btn>
              <v-btn color="primary" @click="submitRating">Submit</v-btn>
            </template>
            <template v-else>
              <v-spacer></v-spacer>
              <v-btn color="primary" @click="isEditingRating = true">Edit</v-btn>
            </template>
          </v-card-actions>
        </v-card>
      </v-dialog>

      <!-- Delete Rating Confirmation Dialog -->
      <v-dialog v-model="showDeleteRatingDialog" max-width="400px">
        <v-card>
          <v-card-title class="font-display text-h6 font-weight-bold">Delete Rating</v-card-title>
          <v-card-text>
            Are you sure you want to delete this rating? This action cannot be undone.
          </v-card-text>
          <v-card-actions>
            <v-spacer></v-spacer>
            <v-btn color="error" variant="text" @click="deleteRating">Delete</v-btn>
            <v-btn variant="text" @click="showDeleteRatingDialog = false">Cancel</v-btn>
          </v-card-actions>
        </v-card>
      </v-dialog>
    </v-container>

    <!-- Edit Beverage Dialog -->
    <v-dialog v-model="showEditDialog" max-width="600px">
      <v-card>
        <v-card-title class="font-display text-h6 font-weight-bold">
          Edit Beverage
        </v-card-title>
        <v-card-text>
          <BeverageForm
            :beverageBrands="beverageBrands"
            :beverageNames="beverageNames"
            :initialBeverage="beverage"
            @add-beverage="handleEditBeverage"
          />
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="showEditDialog = false">
            Cancel
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <CupDialog
      v-model="showCupDialog"
      :bags="beverage.bags || []"
      :preset-beverage="beverage"
      @saved="$emit('refresh-beverage')"
    />

    <BagFormDialog
      v-if="inventory"
      v-model="showBagDialog"
      :type="beverage.type"
      :preset-beverage="beverage"
      @saved="$emit('refresh-beverage')"
    />

    <v-snackbar v-model="errorSnackbar" :timeout="3000" color="error" location="top">
      {{ errorMessage }}
    </v-snackbar>
  </template>

  <script>
  import axios from "@/axios";
  import BeverageForm from "./BeverageForm.vue";
  import BagFormDialog from "./BagFormDialog.vue";
  import CupDialog from "./CupDialog.vue";
  import { BEVERAGE_TYPES, detailNote, detailsToForm, typeLabel } from "../beverageTypes";
  import { INVENTORY_TYPES, daysSince, fillLabel, formatGrams, formatShortDate, packLabel, statusInfo } from "../inventory";

  export default {
    components: {
      BeverageForm,
      BagFormDialog,
      CupDialog,
    },
    props: {
      beverage: {
        type: Object,
        required: true,
      },
      beverageBrands: {
        type: Array,
        required: true,
      },
      beverageNames: {
        type: Array,
        required: true,
      },
    },
    data() {
      return {
        showRatingDialog: false,
        isEditingRating: false,
        showEditDialog: false,
        showBagDialog: false,
        showCupDialog: false,
        viewedRating: null,
        showDeleteRatingDialog: false,
        editingRatingId: null,
        ratingToDelete: null,
        newRating: {
          score: null,
          comment: "",
          attributes: {},
          taster: null,
          created_at: null,
        },
        valid: false,
        newBarcode: "",
        errorSnackbar: false,
        errorMessage: "",
      };
    },
    computed: {
      inventory() {
        return INVENTORY_TYPES[this.beverage.type];
      },
      detailFields() {
        return BEVERAGE_TYPES[this.beverage.type]?.detailFields || [];
      },
      formDetails() {
        return detailsToForm(this.beverage.type, this.beverage.details);
      },
      visibleDetailFields() {
        return this.detailFields.filter((field) => this.hasValue(this.formDetails[field.key]));
      },
      ratingAttributeFields() {
        return BEVERAGE_TYPES[this.beverage.type]?.ratingAttributeFields || [];
      },
      ratingDialogTitle() {
        if (!this.isEditingRating) return "Rating";
        return this.editingRatingId ? "Edit Rating" : "Add a New Rating";
      },
    },
    methods: {
      detailNote,
      typeLabel,
      formatGrams,
      formatShortDate,
      bagStatusLabel(status) {
        return statusInfo(status, this.beverage.type).label || status;
      },
      bagStatusIcon(status) {
        return statusInfo(status, this.beverage.type).icon;
      },
      // "4 × 16 oz · 3 left" for cider, "750 ml · half full" for whiskey.
      stockLine(bag) {
        const parts = [packLabel(bag)];
        if (this.beverage.type === "cider" && bag.status === "stocked") parts.push(`${bag.quantity_left} left`);
        if (this.beverage.type === "whiskey" && bag.status === "open") parts.push(fillLabel(bag.fill_pct ?? 100).toLowerCase());
        return parts.filter(Boolean).join(" · ");
      },
      hasValue(value) {
        return value !== null && value !== undefined && value !== "";
      },
      fieldInputType(field) {
        if (field.type === "number") return "number";
        if (field.type === "date") return "date";
        return "text";
      },
      formatDate(isoString) {
        return new Date(isoString).toLocaleDateString(undefined, {
          year: "numeric",
          month: "short",
          day: "numeric",
        });
      },
      nowLocalDatetime() {
        const now = new Date();
        const pad = (n) => String(n).padStart(2, "0");
        return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
      },
      // "Roasted Nov 30 · 8d off roast · 16g" for cups from a bag. Older
      // reviews kept roast date in their attributes, before bags existed.
      cupContext(rating) {
        const parts = [];
        const roastDate = rating.roast_date || rating.attributes?.roast_date;
        if (roastDate) {
          parts.push(`Roasted ${formatShortDate(roastDate)}`);
          const off = rating.days_off_roast ?? (rating.created_at ? daysSince(roastDate) - daysSince(rating.created_at.slice(0, 10)) : null);
          if (off !== null) parts.push(`${off}d off roast`);
        }
        if (rating.draw_grams) parts.push(formatGrams(rating.draw_grams));
        if (rating.consumption_location) parts.push(rating.consumption_location);
        return parts.join(" · ");
      },
      openAddRating() {
        if (this.beverage.type === "coffee") {
          this.showCupDialog = true;
          return;
        }
        this.viewedRating = null;
        this.editingRatingId = null;
        this.newRating = { score: null, comment: "", attributes: {}, taster: null, created_at: this.nowLocalDatetime() };
        this.isEditingRating = true;
        this.showRatingDialog = true;
      },
      openRatingView(rating) {
        this.viewedRating = rating;
        this.editingRatingId = rating.id;
        this.newRating = {
          score: rating.score,
          comment: rating.comment || "",
          attributes: { ...(rating.attributes || {}) },
          draw_grams: rating.draw_grams ?? "",
          consumption_location: rating.consumption_location || "",
          taster: rating.taster,
          created_at: rating.created_at ? rating.created_at.slice(0, 16) : this.nowLocalDatetime(),
        };
        this.isEditingRating = false;
        this.showRatingDialog = true;
      },
      closeRatingDialog() {
        this.showRatingDialog = false;
        this.isEditingRating = false;
        this.editingRatingId = null;
      },
      async submitRating() {
        if (!this.valid) {
          return;
        }

        try {
          if (this.editingRatingId) {
            await axios.put(`/api/ratings/${this.editingRatingId}`, this.newRating);
          } else {
            await axios.post(`/api/beverages/${this.beverage.id}/ratings`, this.newRating);
          }
          this.$emit("refresh-beverage"); // Emit an event to refresh the beverage details
          this.closeRatingDialog();
        } catch (error) {
          console.error("Error saving rating:", error);
        }
      },
      confirmDeleteFromEdit() {
        this.ratingToDelete = { id: this.editingRatingId };
        this.showRatingDialog = false;
        this.showDeleteRatingDialog = true;
      },
      async deleteRating() {
        if (!this.ratingToDelete) return;

        try {
          await axios.delete(`/api/ratings/${this.ratingToDelete.id}`);
          this.$emit("refresh-beverage");
        } catch (error) {
          console.error("Error deleting rating:", error);
        } finally {
          this.showDeleteRatingDialog = false;
          this.ratingToDelete = null;
        }
      },
      async addBarcode() {
        if (!this.newBarcode.trim()) return;

        try {
          const response = await axios.post(`/api/beverages/${this.beverage.id}/barcodes`, {
            code: this.newBarcode,
          });
          this.beverage.barcodes.push(response.data);
          this.newBarcode = '';
        } catch (error) {
          if (error.response && error.response.data.error) {
            this.errorMessage = error.response.data.error;
            this.errorSnackbar = true;
          } else {
            console.error('An unexpected error occurred:', error);
          }
        }
    },
    async deleteBarcode(barcode) {
      try {
        const barcodeId = this.beverage.barcodes.find((b) => b === barcode).id;
        await axios.delete(`/api/barcodes/${barcodeId}`);
        this.beverage.barcodes = this.beverage.barcodes.filter((b) => b !== barcode);
      } catch (error) {
        console.error('Error deleting barcode:', error);
      }
    },
    async handleEditBeverage(formData) {
      try {
        await axios.put(`/api/beverages/${this.beverage.id}`, formData, {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        });
        this.$emit("refresh-beverage");
        this.showEditDialog = false;
      } catch (error) {
        this.errorMessage = "Error updating beverage: " + (error.response?.data?.message || error.message);
        this.errorSnackbar = true;
      }
    },
    },
  };
  </script>
