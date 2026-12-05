<template>
  <!-- Sales by outlet, split by payment method: one row per outlet, one column per method, and a total row. -->
  <section class="space-y-2">
    <div class="flex flex-wrap items-baseline justify-between gap-2">
      <h2 :class="headingClass">{{ title }}</h2>
      <span v-if="subtitle" class="text-p-sm text-ink-gray-5">{{ subtitle }}</span>
    </div>
    <div class="overflow-x-auto">
      <List :columns="columns" :class="[card ? 'card' : '-mx-3', 'list-row-px-3']" :style="{ minWidth: minWidth + 'px' }">
        <ListHeader>
          <ListHeaderCell>Outlet</ListHeaderCell>
          <ListHeaderCell class="justify-end">Orders</ListHeaderCell>
          <ListHeaderCell class="justify-end">Sales</ListHeaderCell>
          <ListHeaderCell v-for="m in modes" :key="m" class="justify-end" :title="m"><span class="truncate">{{ m }}</span></ListHeaderCell>
          <ListHeaderCell class="justify-end">Tips</ListHeaderCell>
        </ListHeader>
        <ListRow v-for="o in shown" :key="o.pos_profile" class="min-h-10" @click="emit('open', o.pos_profile)">
          <ListCell class="min-w-0"><span class="truncate text-base-medium">{{ o.pos_profile }}</span></ListCell>
          <ListCell class="justify-end num">{{ o.order_count }}</ListCell>
          <ListCell class="justify-end num font-medium">{{ format(o.total_sales) }}</ListCell>
          <ListCell v-for="m in modes" :key="m" class="justify-end num" :class="o.payments[m] ? 'text-ink-gray-8' : 'text-ink-gray-4'">{{ o.payments[m] ? format(o.payments[m]) : '–' }}</ListCell>
          <ListCell class="justify-end num text-ink-gray-6">{{ o.tips ? format(o.tips) : '–' }}</ListCell>
        </ListRow>
        <ListRow v-if="shown.length > 1" class="min-h-10 border-t border-outline-gray-3 bg-surface-gray-1">
          <ListCell class="text-base-semibold">Total</ListCell>
          <ListCell class="justify-end num font-semibold">{{ total.orders }}</ListCell>
          <ListCell class="justify-end num font-semibold">{{ format(total.sales) }}</ListCell>
          <ListCell v-for="m in modes" :key="m" class="justify-end num font-semibold">
            <span>{{ format(total.byMode[m]) }}<span class="ml-1 text-xs font-normal text-ink-gray-5">{{ share(total.byMode[m]) }}</span></span>
          </ListCell>
          <ListCell class="justify-end num font-semibold">{{ format(total.tips) }}</ListCell>
        </ListRow>
      </List>
    </div>
    <p v-if="!shown.length" class="px-1 py-2 text-p-sm text-ink-gray-5">No sales in this period.</p>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from 'frappe-ui/list'

const props = defineProps({
  outlets: { type: Array, default: () => [] },
  /** payment methods, largest first (get_dashboard's payment_modes) */
  modes: { type: Array, default: () => [] },
  format: { type: Function, required: true },
  title: { type: String, default: 'Sales by outlet and payment method' },
  subtitle: String,
  headingClass: { type: String, default: 'text-base-semibold' },
  card: Boolean,
})
const emit = defineEmits(['open'])

// outlets with no sales in the period add nothing to this table
const shown = computed(() => props.outlets.filter((o) => o.order_count || o.total_sales).map((o) => ({ ...o, payments: o.payments || {} })))
const columns = computed(() => ['minmax(160px,1fr)', '5.5rem', '8rem', ...props.modes.map(() => '8.5rem'), '7rem'])
const minWidth = computed(() => 160 + 88 + 128 + props.modes.length * 136 + 112 + 24)
const total = computed(() => {
  const t = { orders: 0, sales: 0, tips: 0, byMode: {} }
  for (const o of shown.value) {
    t.orders += o.order_count || 0
    t.sales += o.total_sales || 0
    t.tips += o.tips || 0
    for (const m of props.modes) t.byMode[m] = (t.byMode[m] || 0) + (o.payments[m] || 0)
  }
  return t
})
const paid = computed(() => props.modes.reduce((a, m) => a + (total.value.byMode[m] || 0), 0))
const share = (v) => (paid.value && v ? Math.round((v / paid.value) * 100) + '%' : '')
</script>
