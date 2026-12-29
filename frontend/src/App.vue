<template>
  <v-app>
    <v-app-bar v-if="authChecked && currentUser" flat color="background">
      <v-container class="d-flex align-center py-0">
        <span class="font-display text-h5 font-weight-bold">Cask &amp; Cup</span>
        <v-spacer></v-spacer>
        <span class="text-body-2 mr-3 text-medium-emphasis d-none d-sm-inline">
          {{ currentUser.display_name || currentUser.email }}
        </span>
        <v-btn
          icon
          variant="text"
          size="small"
          :title="isDark ? 'Switch to light mode' : 'Switch to dark mode'"
          @click="toggleTheme"
        >
          <v-icon>{{ isDark ? "mdi-weather-sunny" : "mdi-weather-night" }}</v-icon>
        </v-btn>
        <v-btn icon variant="text" size="small" title="Send feedback" aria-label="Send feedback" @click="showFeedback = true">
          <v-icon>mdi-message-alert-outline</v-icon>
        </v-btn>
        <v-btn
          icon
          variant="text"
          size="small"
          :title="settingsTitle"
          aria-label="Settings"
          @click="showSettings = true"
        >
          <v-badge v-if="feedbackNew + invitations" :content="feedbackNew + invitations" color="error" floating>
            <v-icon>mdi-cog</v-icon>
          </v-badge>
          <v-icon v-else>mdi-cog</v-icon>
        </v-btn>
        <v-btn size="small" variant="text" @click="handleLogout">Log out</v-btn>
      </v-container>
    </v-app-bar>

    <SettingsPanel
      v-model="showSettings"
      :is-admin="Boolean(currentUser?.is_admin)"
      :feedback-new="feedbackNew"
      @update:model-value="onSettingsToggled"
      @open-inbox="showInbox = true"
    />
    <FeedbackDialog v-model="showFeedback" :view="feedbackView" />
    <FeedbackInbox v-if="currentUser?.is_admin" v-model="showInbox" @changed="loadFeedbackSummary" />

    <v-main>
      <v-container v-if="!authChecked">
        <!-- Waiting on the initial auth check -->
      </v-container>
      <LoginView v-else-if="!currentUser" @logged-in="handleLoggedIn" />
      <v-container v-else>
        <!-- Hidden rather than removed while a beverage is open, so going back
             finds the list as it was (scroll position, expanded sections). -->
        <div v-show="!selectedBeverage">
          <v-tabs :model-value="selectedType" color="primary" class="mb-4" @update:model-value="onTabChange">
            <v-tab v-for="tab in typeTabs" :key="tab.value" :value="tab.value">{{ tab.label }}</v-tab>
          </v-tabs>
          <!-- Each type has the user's inventory alongside the full list. -->
          <v-btn-toggle
            v-if="inventoryType"
            :model-value="view"
            mandatory
            color="primary"
            variant="outlined"
            density="compact"
            class="mb-4"
            @update:model-value="onViewChange"
          >
            <v-btn value="inventory" prepend-icon="mdi-package-variant-closed">{{ inventoryType.mine }}</v-btn>
            <v-btn value="catalog" prepend-icon="mdi-format-list-bulleted">{{ inventoryType.all }}</v-btn>
          </v-btn-toggle>
          <InventoryView
            v-if="showInventory"
            ref="inventory"
            :key="selectedType"
            :type="selectedType"
            :pending-import="pendingImport"
            @import-opened="pendingImport = null"
            @loaded="stockCounts[selectedType] = $event"
            @view-beverage="viewBeverage"
          />
          <BeverageTable
            v-else
            :beverages="beverages"
            :beverageBrands="beverageBrands"
            :beverageNames="beverageNames"
            :show-type-column="!selectedType"
            :selected-type="selectedType"
            :initial-page="page"
            :initial-items-per-page="itemsPerPage"
            :initial-sort-by="sortBy"
            @add-beverage="addBeverage"
            @view-beverage="viewBeverage"
            @delete-beverage="deleteBeverage"
            @refresh-beverages="fetchBeverages"
            @update:page="onPageChange"
            @update:items-per-page="onItemsPerPageChange"
            @update:sort-by="onSortByChange"
          />
        </div>
        <!-- Beverage Details -->
        <BeverageDetails
          v-if="selectedBeverage"
          :beverage="selectedBeverage"
          :beverageBrands="beverageBrands"
          :beverageNames="beverageNames"
          @go-back="goBack"
          @refresh-beverage="refreshBeverage"
        />
      </v-container>
    </v-main>

    <v-footer app color="background" class="justify-center text-caption text-medium-emphasis font-mono">
      <button type="button" class="build-link" title="What's new" @click="openReleaseNotes">
        Built {{ buildDate }}
        <span v-if="unseenNotes" class="new-dot" aria-label="New release notes"></span>
      </button>
    </v-footer>
    <ReleaseNotes v-model="showReleaseNotes" :build-date="buildDate" />
  </v-app>
</template>

<script>
import BeverageTable from "./components/BeverageTable.vue";
import ReleaseNotes from "./components/ReleaseNotes.vue";
import { LATEST_RELEASE } from "./releaseNotes";
import BeverageDetails from "./components/BeverageDetails.vue";
import InventoryView from "./components/InventoryView.vue";
import BeverageForm from "./components/BeverageForm.vue";
import LoginView from "./components/LoginView.vue";
import SettingsPanel from "./components/SettingsPanel.vue";
import FeedbackDialog from "./components/FeedbackDialog.vue";
import FeedbackInbox from "./components/FeedbackInbox.vue";
import axios from "./axios";
import { fetchCurrentUser, logout } from "./services/auth";
import { BEVERAGE_TYPE_OPTIONS } from "./beverageTypes";
import { INVENTORY_TYPES } from "./inventory";
import { decodeImportFragment } from "./bookmarklet";

const PENDING_IMPORT_KEY = "cask-and-cup:pending-import";
const LAST_TAB_KEY = "cask-and-cup:last-tab";
const NOTES_SEEN_KEY = "cask-and-cup:release-notes-seen";

function lastSeenRelease() {
  try {
    return localStorage.getItem(NOTES_SEEN_KEY) || "";
  } catch (e) {
    return LATEST_RELEASE; // Can't remember what was seen: don't nag.
  }
}

// The "Add to Cask & Cup" bookmarklet/Shortcut opens the app with product data
// in #import=…. Stash it before anything else (an SSO login redirect would
// drop the fragment) and clean it out of the address bar.
function takeImportFromUrl() {
  const data = decodeImportFragment(window.location.hash);
  if (data) {
    try {
      sessionStorage.setItem(PENDING_IMPORT_KEY, JSON.stringify(data));
    } catch (e) {
      /* storage unavailable; still usable for this page load */
    }
    window.history.replaceState({}, "", window.location.pathname + window.location.search);
    return data;
  }
  try {
    const stored = sessionStorage.getItem(PENDING_IMPORT_KEY);
    return stored ? JSON.parse(stored) : null;
  } catch (e) {
    return null;
  }
}
import { getStoredTheme, setStoredTheme, themeNameFor, familyFromThemeName, isDarkThemeName } from "./theme";

export default {
  components: {
    BeverageTable,
    ReleaseNotes,
    BeverageDetails,
    BeverageForm,
    InventoryView,
    LoginView,
    SettingsPanel,
    FeedbackDialog,
    FeedbackInbox,
  },
  data() {
    return {
      typeTabs: [{ value: null, label: "All" }, ...BEVERAGE_TYPE_OPTIONS.map((o) => ({ value: o.value, label: o.title }))],
      // Under each type's tab: "inventory" (what the user has) or "catalog"
      // (the full list). The All tab always shows the catalog.
      view: "inventory",
      // Inventory entries per type, e.g. { coffee: 12 }; see defaultView.
      stockCounts: {},
      // Requests to share inventory that are waiting for this user's answer.
      invitations: 0,
      // Product data from the bookmarklet/Shortcut, waiting to become a bag.
      pendingImport: null,
      selectedType: null,
      page: 1,
      itemsPerPage: 10,
      sortBy: [],
      beverages: [],
      beverageBrands: [],
      beverageNames: [],
      selectedBeverage: null,
      // How far down the list was when a beverage was opened from it.
      listScrollY: 0,
      authChecked: false,
      currentUser: null,
      showSettings: false,
      showFeedback: false,
      showInbox: false,
      showReleaseNotes: false,
      unseenNotes: lastSeenRelease() < LATEST_RELEASE,
      // New (untriaged) feedback, for admins' badge.
      feedbackNew: 0,
      buildDate: new Date(__BUILD_TIME__).toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
        timeZoneName: 'short',
      }),
    };
  },
  computed: {
    inventoryType() {
      return INVENTORY_TYPES[this.selectedType] || null;
    },
    showInventory() {
      return Boolean(this.inventoryType) && this.view === "inventory";
    },
    settingsTitle() {
      const news = [];
      if (this.feedbackNew) news.push(`${this.feedbackNew} new feedback`);
      if (this.invitations) news.push(`${this.invitations} sharing invitation${this.invitations === 1 ? "" : "s"}`);
      return ["Settings", ...news].join(" · ");
    },
    // Where the user is, in words, for feedback reports.
    feedbackView() {
      const tab = this.typeTabs.find((t) => t.value === this.selectedType)?.label || "All";
      if (this.selectedBeverage) return `${tab} › ${this.selectedBeverage.brand || ""} ${this.selectedBeverage.name || ""}`.trim();
      if (this.inventoryType) return `${tab} › ${this.view === "inventory" ? this.inventoryType.mine : this.inventoryType.all}`;
      return tab;
    },
    isDark() {
      return isDarkThemeName(this.$vuetify.theme.global.name);
    },
  },
  watch: {
    currentUser(user) {
      if (user?.is_admin) this.loadFeedbackSummary();
      else this.feedbackNew = 0;
    },
    // Runs before the page re-renders, while the list is still showing.
    async selectedBeverage(now, before) {
      if (now && !before) {
        this.listScrollY = window.scrollY;
        await this.$nextTick();
        window.scrollTo({ top: 0, behavior: "instant" });
      } else if (!now && before) {
        // A review or edit may have changed what the bags show.
        this.$refs.inventory?.refresh();
        await this.$nextTick();
        window.scrollTo({ top: this.listScrollY, behavior: "instant" });
        window.history.scrollRestoration = "auto";
      }
    },
    showInbox(open) {
      if (!open) this.loadFeedbackSummary();
    },
  },
  methods: {
    // Coffee opens on the inventory; other types do once there's something in it.
    defaultView(type) {
      return type === "coffee" || this.stockCounts[type] ? "inventory" : "catalog";
    },
    async loadStockCounts() {
      try {
        const { data } = await axios.get("/api/bags/counts");
        this.stockCounts = data;
      } catch (e) {
        this.stockCounts = {};
      }
    },
    async loadInvitations() {
      try {
        const { data } = await axios.get("/api/sharing");
        this.invitations = data.links.filter((l) => l.status === "received").length;
      } catch (e) {
        this.invitations = 0;
      }
    },
    async refreshBeverage() {
      await Promise.all([this.fetchBeverageDetails(this.selectedBeverage.id), this.loadStockCounts()]);
    },
    async loadFeedbackSummary() {
      if (!this.currentUser?.is_admin) return;
      try {
        const { data } = await axios.get("/api/feedback/summary");
        this.feedbackNew = data.new;
      } catch (e) {
        this.feedbackNew = 0;
      }
    },
    toggleTheme() {
      const family = familyFromThemeName(this.$vuetify.theme.global.name);
      const next = themeNameFor(family, !this.isDark);
      this.$vuetify.theme.global.name = next;
      setStoredTheme(next);
    },
    async handleLoggedIn(user) {
      await this.loadStockCounts();
      this.loadInvitations();
      await this.applyStateFromUrl();
      this.takePendingImport();
      this.currentUser = user;
    },
    takePendingImport() {
      const data = takeImportFromUrl();
      if (!data) return;
      try {
        sessionStorage.removeItem(PENDING_IMPORT_KEY);
      } catch (e) {
        /* ignore */
      }
      this.selectedBeverage = null;
      if (this.selectedType !== "coffee") {
        this.selectedType = "coffee";
        this.fetchBeverages();
      }
      this.view = "inventory";
      this.pendingImport = data;
      this.syncUrl();
    },
    async handleLogout() {
      try {
        await logout();
      } catch (error) {
        console.error("Error logging out:", error);
      }
      this.currentUser = null;
      this.selectedBeverage = null;
    },
    async fetchBeverages() {
      try {
        const params = this.selectedType ? { type: this.selectedType } : {};
        const response = await axios.get(`/api/beverages`, { params });
        const beveragesData = response.data;

        // Populate dropdown options with unique values
        this.beverageBrands = [...new Set(beveragesData.map((b) => b.brand))];
        this.beverageNames = [...new Set(beveragesData.map((b) => b.name))];

        // Update the beverages array
        this.beverages = beveragesData;
      } catch (error) {
        console.error("Error fetching beverages:", error);
      }
    },
    async fetchBeverageDetails(beverageId) {
      if (!beverageId) {
        console.error("Invalid beverage ID:", beverageId);
        return;
      }

      try {
        const response = await axios.get(`/api/beverages/${beverageId}`);
        this.selectedBeverage = response.data;
      } catch (error) {
        console.error("Error fetching beverage details:", error);
      }
    },
    onViewChange(newView) {
      this.view = newView;
      if (newView === "catalog") this.fetchBeverages();
      this.syncUrl(true);
    },
    onSettingsToggled(open) {
      // Discounts, sharing or brand names may have changed.
      if (!open) {
        this.loadInvitations();
        this.loadStockCounts();
        this.$refs.inventory?.refresh();
        this.fetchBeverages();
      }
    },
    onTabChange(newType) {
      this.selectedType = newType;
      this.view = this.defaultView(newType);
      this.loadStockCounts(); // for next time: others may share something
      this.page = 1;
      this.fetchBeverages();
      this.syncUrl();
    },
    onPageChange(newPage) {
      this.page = newPage;
      this.syncUrl();
    },
    onItemsPerPageChange(newVal) {
      this.itemsPerPage = newVal;
      this.syncUrl();
    },
    onSortByChange(newVal) {
      this.sortBy = newVal;
      this.syncUrl();
    },
    async viewBeverage(beverageId) {
      await this.fetchBeverageDetails(beverageId);
      // The list's position is restored by the selectedBeverage watcher; the
      // browser's own attempt would run against the wrong page height.
      window.history.scrollRestoration = "manual";
      this.syncUrl(true);
    },
    goBack() {
      window.history.back();
    },
    syncUrl(push = false) {
      const params = new URLSearchParams();
      if (this.selectedType) params.set("type", this.selectedType);
      // Coffee's inventory is always its default, so its links leave it out.
      if (this.inventoryType && (this.selectedType !== "coffee" || this.view === "catalog")) params.set("view", this.view);
      if (this.page > 1) params.set("page", this.page);
      if (this.itemsPerPage !== 10) params.set("perPage", this.itemsPerPage);
      if (this.sortBy && this.sortBy.length) {
        const { key, order } = this.sortBy[0];
        params.set("sort", `${key}:${order}`);
      }
      if (this.selectedBeverage) params.set("beverage", this.selectedBeverage.id);
      const query = params.toString();
      const url = window.location.pathname + (query ? `?${query}` : "");
      this.rememberTab();
      if (push) {
        window.history.pushState({}, "", url);
      } else {
        window.history.replaceState({}, "", url);
      }
    },
    openReleaseNotes() {
      this.showReleaseNotes = true;
      this.unseenNotes = false;
      try {
        localStorage.setItem(NOTES_SEEN_KEY, LATEST_RELEASE);
      } catch (e) {
        /* ignore */
      }
    },
    rememberTab() {
      try {
        localStorage.setItem(LAST_TAB_KEY, JSON.stringify({ type: this.selectedType, view: this.view }));
      } catch (e) {
        /* storage unavailable: nothing to remember */
      }
    },
    // Opening the app with no link (e.g. from the home screen) returns to the
    // tab used last on this device, such as Coffee › My bags.
    restoreLastTab() {
      if (window.location.search) return;
      let last;
      try {
        last = JSON.parse(localStorage.getItem(LAST_TAB_KEY) || "null");
      } catch (e) {
        return;
      }
      if (!last || !this.typeTabs.some((t) => t.value === last.type)) return;
      const params = new URLSearchParams();
      if (last.type) params.set("type", last.type);
      if (last.type && last.view === "catalog") params.set("view", "catalog");
      const query = params.toString();
      if (query) window.history.replaceState({}, "", `${window.location.pathname}?${query}`);
    },
    async applyStateFromUrl() {
      const params = new URLSearchParams(window.location.search);
      // ?view=inventory on its own is the older inventory link (still used by
      // bookmarklets already installed); it means the Coffee tab's bags.
      this.selectedType = params.get("type") || (params.get("view") === "inventory" ? "coffee" : null);
      this.view = ["catalog", "inventory"].includes(params.get("view")) ? params.get("view") : this.defaultView(this.selectedType);
      this.page = parseInt(params.get("page"), 10) || 1;
      this.itemsPerPage = parseInt(params.get("perPage"), 10) || 10;

      const sortParam = params.get("sort");
      if (sortParam) {
        const [key, order] = sortParam.split(":");
        this.sortBy = key ? [{ key, order: order || "asc" }] : [];
      } else {
        this.sortBy = [];
      }

      const beverageId = params.get("beverage");
      // Going back: show the list right away and refresh it in place.
      if (!beverageId) this.selectedBeverage = null;

      await this.fetchBeverages();

      if (beverageId) {
        await this.fetchBeverageDetails(Number(beverageId));
      }
    },
    async addBeverage(formData) {
      try {
        await axios.post(`/api/beverages`, formData, {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        });
        this.fetchBeverages(); // Refresh the beverage list after adding a new beverage
      } catch (error) {
        console.error("Error adding beverage:", error);
      }
    },
    async deleteBeverage(beverage) {
      try {
        await axios.delete(`/api/beverages/${beverage.id}`);
        this.fetchBeverages(); // Refresh the beverage list after deletion
      } catch (error) {
        console.error("Error deleting beverage:", error);
      }
    },
  },
  async mounted() {
    console.log("Running in", import.meta.env.MODE, "mode.");

    // Follow the system preference live until the user manually picks a theme.
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
      if (!getStoredTheme()) {
        this.$vuetify.theme.global.name = themeNameFor("cellar", e.matches);
      }
    });

    window.addEventListener("popstate", () => {
      if (this.currentUser) {
        this.applyStateFromUrl();
      }
    });

    // Someone sharing the inventory may have changed it in the meantime.
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState !== "visible" || !this.currentUser) return;
      this.$refs.inventory?.refresh();
      this.loadStockCounts();
      this.loadInvitations();
    });

    // Stash any bookmarklet import before the login check can redirect away.
    takeImportFromUrl();

    try {
      this.currentUser = await fetchCurrentUser();
      if (this.currentUser) {
        // Restore list state (page/sort/etc.) before BeverageTable mounts, so it
        // doesn't briefly mount with an empty beverage list and clamp the page.
        await this.loadStockCounts();
        this.loadInvitations();
        this.restoreLastTab();
        await this.applyStateFromUrl();
        this.takePendingImport();
      }
    } catch (error) {
      console.error("Error checking auth state:", error);
    } finally {
      this.authChecked = true;
    }
  },
};
</script>

<style scoped>
.build-link {
  font: inherit;
  color: inherit;
  background: none;
  border: 0;
  padding: 4px 6px;
  cursor: pointer;
  text-decoration: underline dotted;
  text-underline-offset: 3px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.new-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: rgb(var(--v-theme-primary));
}
</style>
