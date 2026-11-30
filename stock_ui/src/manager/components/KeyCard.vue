<template>
  <div class="rounded-6 border border-outline-amber-2 bg-surface-amber-1 p-3">
    <div class="text-base-semibold">Connect the desktop POS</div>
    <p class="text-p-sm text-ink-gray-7">Type these into the POS (first-time setup, step 2). The secret is shown only now: copy it before you leave this screen.</p>
    <dl class="mt-2 grid grid-cols-[7rem_1fr_auto] items-center gap-x-2 gap-y-1.5 text-sm">
      <template v-for="row in rows" :key="row.label">
        <dt class="text-ink-gray-6">{{ row.label }}</dt>
        <dd class="truncate font-mono">{{ row.value }}</dd>
        <Button size="sm" variant="ghost" icon="lucide-copy" :aria-label="'Copy ' + row.label" @click="copy(row.value)" />
      </template>
    </dl>
  </div>
</template>
<script setup>
import { computed } from 'vue'
import { Button, toast } from 'frappe-ui'
const props = defineProps({ keys: Object })
const rows = computed(() => [
  { label: 'ERPNext URL', value: props.keys.site_url },
  { label: 'API Key', value: props.keys.api_key },
  { label: 'API Secret', value: props.keys.api_secret },
])
async function copy(v) {
  try { await navigator.clipboard.writeText(v); toast.success('Copied') } catch (e) { toast.error('Copy it by hand') }
}
</script>
