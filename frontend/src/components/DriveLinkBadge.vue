<script setup>
// SDD DriveLinkBadge: open the archived receipt in Google Drive (UC-2.4)
defineProps({
  url: { type: String, default: null },
  status: { type: String, default: null }
})
</script>

<template>
  <a v-if="url" :href="url" target="_blank" rel="noopener noreferrer" class="badge badge-info drive">Open in Google Drive ↗</a>
  <span v-else-if="status === 'PENDING_SYNC'" class="badge badge-warn" title="Upload to Google Drive failed; it will be retried">Drive sync pending</span>
  <span v-else-if="status === 'LOCAL'" class="badge badge-muted" title="Stored on the Liquidio server">Stored locally</span>
  <span v-else-if="status === 'MISSING'" class="badge badge-flag" title="The image was lost before it reached Google Drive">Image lost — attach again</span>
</template>

<style scoped>
.drive { text-decoration: none; }
</style>
