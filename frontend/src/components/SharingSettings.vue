<template>
  <div>
    <p class="text-overline text-medium-emphasis mb-1">Sharing</p>
    <p class="text-body-2 mb-2">
      Share parts of your inventory and wishlist. You choose for each item who it's shared with, and they can use and edit it too.
    </p>

    <div v-for="link in received" :key="link.id" class="invitation pa-3 mb-2">
      <div class="text-body-2 mb-2"><strong>{{ link.person.name }}</strong> would like to share inventory with you. Nothing you have is shared until you choose to.</div>
      <v-btn size="small" color="primary" variant="flat" class="mr-2" :loading="busy" @click="accept(link)">Accept</v-btn>
      <v-btn size="small" variant="text" :disabled="busy" @click="remove(link)">Decline</v-btn>
    </div>

    <div v-for="link in accepted" :key="link.id" class="mb-2">
      <div class="d-flex align-center">
        <v-icon size="small" class="mr-2">mdi-account-multiple-outline</v-icon>
        <span class="font-weight-bold flex-grow-1">{{ link.person.name }}</span>
        <v-btn size="small" variant="text" :disabled="busy" @click="stop.link = link; stop.open = true">Stop sharing</v-btn>
      </div>
      <v-switch
        :model-value="link.share_by_default"
        color="primary"
        density="compact"
        hide-details
        :label="`Share new items with ${link.person.name}`"
        @update:model-value="setDefault(link, $event)"
      ></v-switch>
    </div>

    <div v-for="link in sent" :key="link.id" class="d-flex align-center mb-2">
      <v-icon size="small" class="mr-2">mdi-clock-outline</v-icon>
      <span class="flex-grow-1 text-body-2">Waiting for <strong>{{ link.person.name }}</strong> to accept</span>
      <v-btn size="small" variant="text" :disabled="busy" @click="remove(link)">Cancel</v-btn>
    </div>

    <v-menu v-if="people.length">
      <template #activator="{ props }">
        <v-btn v-bind="props" size="small" variant="tonal" color="primary" prepend-icon="mdi-account-plus-outline" :loading="busy">Invite someone</v-btn>
      </template>
      <v-list density="compact">
        <v-list-item v-for="person in people" :key="person.id" :title="person.name" @click="invite(person)"></v-list-item>
      </v-list>
    </v-menu>
    <p v-else-if="loaded && !links.length" class="text-caption text-medium-emphasis">Nobody else has an account yet.</p>
    <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mt-2">{{ error }}</v-alert>

    <v-dialog v-model="stop.open" max-width="400px">
      <v-card v-if="stop.link">
        <v-card-title class="font-display text-h6 font-weight-bold">Stop sharing?</v-card-title>
        <v-card-text>
          Everything stays with whoever added it. You and {{ stop.link.person.name }} will no longer see each other's items.
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="stop.open = false">Cancel</v-btn>
          <v-btn color="error" variant="flat" :loading="busy" @click="remove(stop.link)">Stop sharing</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import axios from "@/axios";

export default {
  data() {
    return { links: [], people: [], loaded: false, busy: false, error: "", stop: { open: false, link: null } };
  },
  computed: {
    received() {
      return this.links.filter((l) => l.status === "received");
    },
    accepted() {
      return this.links.filter((l) => l.status === "accepted");
    },
    sent() {
      return this.links.filter((l) => l.status === "sent");
    },
  },
  mounted() {
    this.run();
  },
  methods: {
    // Makes a change, if any, then reloads.
    async run(change = null) {
      this.busy = true;
      this.error = "";
      try {
        if (change) await change();
      } catch (e) {
        this.error = e.response?.data?.message || e.message;
      }
      try {
        const { data } = await axios.get("/api/sharing");
        this.links = data.links;
        this.people = data.people;
        this.loaded = true;
      } catch (e) {
        this.error = this.error || e.response?.data?.message || e.message;
      }
      this.busy = false;
    },
    invite(person) {
      return this.run(() => axios.post("/api/sharing", { user_id: person.id }));
    },
    accept(link) {
      return this.run(() => axios.post(`/api/sharing/${link.id}/accept`));
    },
    setDefault(link, on) {
      return this.run(() => axios.put(`/api/sharing/${link.id}`, { share_by_default: on }));
    },
    async remove(link) {
      await this.run(() => axios.delete(`/api/sharing/${link.id}`));
      this.stop.open = false;
    },
  },
};
</script>

<style scoped>
.invitation {
  border: 1px solid rgba(var(--v-theme-primary), 0.5);
  border-radius: 8px;
}
</style>
