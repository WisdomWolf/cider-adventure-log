<template>
    <form @submit.prevent="submitBeverage">
    <!-- Type Select (fixed once editing an existing beverage) -->
    <v-select
      v-model="newBeverage.type"
      :items="typeOptions"
      label="Type"
      :disabled="!!initialBeverage"
      required
    ></v-select>

      <!-- Brand Combo Box -->
    <v-combobox
      v-model="newBeverage.brand"
      :items="beverageBrands"
      label="Brand"
      clearable
      required
    >
      <template #clear>
        <v-icon tabindex="-1" @click="clearField('brand')">mdi-close</v-icon>
      </template>
    </v-combobox>

    <!-- Name Combo Box -->
    <v-combobox
      v-model="newBeverage.name"
      :items="beverageNames"
      label="Name"
      clearable
      required
    >
      <template #clear>
        <v-icon tabindex="-1" @click="clearField('name')">mdi-close</v-icon>
      </template>
    </v-combobox>

    <!-- Type-specific detail fields -->
    <template v-for="field in detailFields" :key="field.key">
      <v-textarea
        v-if="field.type === 'textarea'"
        v-model="newBeverage.details[field.key]"
        :label="field.label"
        rows="3"
        clearable
      ></v-textarea>
      <v-text-field
        v-else
        v-model="newBeverage.details[field.key]"
        :label="field.label"
        :type="field.type === 'number' ? 'number' : 'text'"
        :hint="detailNote(field, newBeverage.details)"
        persistent-hint
        step="any"
        clearable
      ></v-text-field>
    </template>

    <!-- Barcode Text Field -->
    <v-text-field
      v-model="newBeverage.barcode"
      label="Barcode (Optional)"
      clearable
    >
      <template #clear>
        <v-icon tabindex="-1" @click="clearField('barcode')">mdi-close</v-icon>
      </template>
    </v-text-field>

    <!-- Description Textarea -->
    <v-textarea
      v-model="newBeverage.description"
      label="Description"
      rows="3"
      clearable
    >
      <template #clear>
        <v-icon tabindex="-1" @click="clearField('description')">mdi-close</v-icon>
      </template>
    </v-textarea>

      <v-img v-if="photoPreview" :src="photoPreview" height="120" max-width="160" class="rounded mb-3" aria-label="Photo"></v-img>
      <v-radio-group v-model="imageOption" label="Image Source" row>
        <v-radio label="Upload Image" value="upload"></v-radio>
        <v-radio label="Provide Image URL" value="url"></v-radio>
      </v-radio-group>

      <v-file-input
        v-if="imageOption === 'upload'"
        v-model="uploadedImage"
        label="Upload Image"
        accept="image/*"
        clearable
      ></v-file-input>

      <v-text-field
        v-if="imageOption === 'url'"
        v-model="newBeverage.image_url"
        label="Image URL"
        clearable
      ></v-text-field>

      <v-btn type="submit" :loading="saving" color="primary" class="font-weight-bold mt-2">{{ initialBeverage ? 'Update Beverage' : 'Add Beverage' }}</v-btn>
    </form>
  </template>

  <script>
  import { BEVERAGE_PHOTO_SIDE, shrinkPhoto } from "../photo";
  import { BEVERAGE_TYPE_OPTIONS, BEVERAGE_TYPES, detailNote, detailsFromForm, detailsToForm } from "../beverageTypes";

  export default {
    props: {
      beverageNames: {
        type: Array,
        required: true,
      },
      beverageBrands: {
        type: Array,
        required: true,
      },
      initialBeverage: {
        type: Object,
        default: null,
      },
      defaultType: {
        type: String,
        default: null,
      },
      saving: {
        type: Boolean,
        default: false,
      },
    },
    data() {
      const details = detailsToForm(this.initialBeverage?.type, this.initialBeverage?.details);
      return {
        typeOptions: BEVERAGE_TYPE_OPTIONS,
        newBeverage: {
          type: this.initialBeverage?.type || this.defaultType || "cider",
          brand: this.initialBeverage?.brand || "",
          name: this.initialBeverage?.name || "",
          barcode: this.initialBeverage?.barcode || "",
          description: this.initialBeverage?.description || "",
          image_url: "",
          details,
        },
        imageOption: "upload", // Default to image upload
        uploadedImage: null, // Holds the uploaded image file
        pickedUrl: "", // Preview of it
      };
    },
    computed: {
      photoPreview() {
        if (this.pickedUrl && this.imageOption === "upload") return this.pickedUrl;
        return this.initialBeverage?.image ? `data:image/jpeg;base64,${this.initialBeverage.image}` : "";
      },
      detailFields() {
        return BEVERAGE_TYPES[this.newBeverage.type]?.detailFields || [];
      },
    },
    watch: {
      uploadedImage(file) {
        if (this.pickedUrl) URL.revokeObjectURL(this.pickedUrl);
        this.pickedUrl = file instanceof Blob ? URL.createObjectURL(file) : "";
      },
      // The form can stay mounted across dialog open/close cycles, so if the
      // active tab changes between opens, re-sync the default for a fresh add.
      defaultType(newType) {
        if (!this.initialBeverage) {
          this.newBeverage.type = newType || "cider";
        }
      },
    },
    methods: {
      detailNote,
      async submitBeverage() {
        const formData = new FormData();

        // Add beverage details to the form data
        formData.append("type", this.newBeverage.type);
        formData.append("brand", this.newBeverage.brand);
        formData.append("name", this.newBeverage.name);
        formData.append("barcode", this.newBeverage.barcode || "");
        formData.append("description", this.newBeverage.description || "");

        for (const [key, value] of Object.entries(detailsFromForm(this.newBeverage.type, this.newBeverage.details))) {
          if (value !== undefined && value !== null) {
            formData.append(key, value);
          }
        }

        // Add image data based on the selected option
        if (this.imageOption === "upload" && this.uploadedImage) {
          formData.append("image", await shrinkPhoto(this.uploadedImage, BEVERAGE_PHOTO_SIDE), "photo.jpg");
        } else if (this.imageOption === "url" && this.newBeverage.image_url) {
          formData.append("image_url", this.newBeverage.image_url);
        }

        // Emit the form data to the parent component
        this.$emit("add-beverage", formData);

        // An edit stays filled in, in case saving fails.
        if (this.initialBeverage) return;

        // Reset the form after submission
        this.newBeverage = {
          type: this.defaultType || "cider",
          brand: "",
          name: "",
          barcode: "",
          description: "",
          image_url: "",
          details: {},
        };
        this.uploadedImage = null;
        this.imageOption = "upload";
      },
      clearField(field) {
        this.newBeverage[field] = "";
      },
    },
  };
  </script>
