<template>
  <Header title="Outlets" :subtitle="list.data ? `${open.length} open` : ''">
    <Button v-if="state.ctx.can_add_outlets" variant="solid" label="Add outlet" icon-left="lucide-plus" :route="{ name: 'outlet-new' }" />
  </Header>
  <div class="space-y-3 px-3 pb-16 pt-4 sm:px-5">
    <p class="text-p-sm text-ink-gray-6">Each outlet is a POS Profile in ERPNext, with its own branch (for its profit and loss) and warehouse (for its stock). The desktop POS at the counter reads everything from it.</p>
    <div class="overflow-x-auto">
      <List :columns="['minmax(200px,1fr)', '12rem', '11rem', '12rem', '6rem']" class="-mx-3 min-w-[760px] list-row-px-3">
        <ListHeader><ListHeaderCell>Outlet</ListHeaderCell><ListHeaderCell>Warehouse</ListHeaderCell><ListHeaderCell>POS user</ListHeaderCell><ListHeaderCell>Guest QR orders</ListHeaderCell><ListHeaderCell>Tables</ListHeaderCell></ListHeader>
        <ListRows :items="list.data || []" v-slot="{ item }">
          <ListRow class="relative min-h-12">
            <button type="button" class="absolute inset-0 rounded-6" :aria-label="'Open ' + item.name" @click="edit(item)" />
            <ListCell class="flex-col !items-start">
              <span class="flex items-center gap-2 text-base" :class="item.disabled ? 'text-ink-gray-5' : ''">{{ item.name }}<Badge v-if="item.disabled" label="Closed" theme="gray" /></span>
              <span class="text-xs text-ink-gray-5">{{ item.company }}{{ item.branch ? ' · branch ' + item.branch : ' · no branch' }}</span>
            </ListCell>
            <ListCell class="truncate text-sm text-ink-gray-6">{{ item.warehouse }}</ListCell>
            <ListCell class="truncate text-sm text-ink-gray-6">{{ item.pos_users.length ? item.pos_users[0] + (item.pos_users.length > 1 ? ` +${item.pos_users.length - 1}` : '') : '—' }}</ListCell>
            <ListCell class="text-sm">
              <span v-if="item.servepos_enable_guest_calling" class="flex flex-wrap gap-1">
                <Badge theme="green" :label="checkLabel(item.servepos_guest_order_check)" />
                <Badge v-if="item.servepos_allow_legacy_qr" theme="orange" label="Old QR codes on" />
              </span>
              <span v-else class="text-ink-gray-4">Off</span>
            </ListCell>
            <ListCell class="text-sm text-ink-gray-6">{{ item.tables || '—' }}</ListCell>
          </ListRow>
        </ListRows>
      </List>
    </div>
    <div v-if="list.loading && !list.data" class="py-10"><LoadingText /></div>
  </div>

  <Dialog v-model:open="dlg.open" :title="dlg.f.name" size="xl">
    <div class="space-y-4">
      <FormControl label="Name guests see on the QR menu" v-model="dlg.f.servepos_restaurant_display_name" />
      <label class="flex items-center justify-between text-base">Guests can order from the table QR code <Switch v-model="dlg.f.servepos_enable_guest_calling" /></label>
      <template v-if="dlg.f.servepos_enable_guest_calling">
        <FormControl type="select" label="Check guest orders" v-model="dlg.f.servepos_guest_order_check" :options="checks" />
        <p class="-mt-2 text-p-sm text-ink-gray-5">{{ checkHelp[dlg.f.servepos_guest_order_check] }}</p>
        <div class="grid grid-cols-2 gap-3">
          <FormControl type="time" label="Guest orders from" v-model="dlg.f.servepos_guest_order_start_time" />
          <FormControl type="time" label="Until" v-model="dlg.f.servepos_guest_order_end_time" />
        </div>
        <label class="flex items-start justify-between gap-3 text-base">
          <span>Accept old QR codes<span class="block text-p-sm text-ink-gray-5">Only while the new codes (with each table's secret key) are being put on the tables. Old codes can be used from anywhere, so every order from one waits for the cashier. Turn this off once the new codes are up.</span></span>
          <Switch v-model="dlg.f.servepos_allow_legacy_qr" />
        </label>
      </template>
      <div v-if="dlg.f.pos_users && dlg.f.pos_users.length && setupInfo.can_manage_users" class="rounded-6 border border-outline-gray-2 p-3">
        <div class="text-base-semibold">POS user</div>
        <p class="text-p-sm text-ink-gray-6">{{ dlg.f.pos_users.join(', ') }}. If a POS computer was lost or its key leaked, make a new key: the old one stops working, and every POS of this outlet needs the new key (Supervisor tools › System › Edit connection).</p>
        <Button class="mt-2" label="Make a new POS key" icon-left="lucide-key-round" @click="newKey(dlg.f.pos_users[0])" />
        <KeyCard v-if="dlg.key" class="mt-3" :keys="dlg.key" />
      </div>
    </div>
    <template #actions="{ close }">
      <div class="flex justify-between gap-2">
        <Button variant="ghost" :theme="dlg.f.disabled ? 'gray' : 'red'" :label="dlg.f.disabled ? 'Reopen outlet' : 'Close outlet'" @click="toggleClosed(close)" />
        <div class="flex gap-2"><Button label="Cancel" @click="close" /><Button variant="solid" label="Save" :loading="dlg.busy" @click="save(close)" /></div>
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, reactive, ref, onMounted } from 'vue'
import { Badge, Button, Dialog, FormControl, LoadingText, Switch, dialog } from 'frappe-ui'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import Header from '../../components/Header.vue'
import KeyCard from '../components/KeyCard.vue'
import { useRead, get, post, act } from '../api'
import { state } from '../state'

const list = useRead('outlets.list_outlets', {})
const open = computed(() => (list.data || []).filter((o) => !o.disabled))
const setupInfo = ref({})
onMounted(async () => { try { setupInfo.value = await get('outlets.get_options') } catch (e) { /* list still works */ } })

const checks = [
  { label: 'Confirm the first order from each phone', value: 'Confirm the first order from each phone' },
  { label: 'Confirm every order', value: 'Confirm every order' },
  { label: 'Send every order to the POS', value: 'Send every order to the POS' },
]
const checkHelp = {
  'Confirm the first order from each phone': 'Recommended. A new phone’s first order waits on the POS until the cashier accepts it; after that, its orders go straight through.',
  'Confirm every order': 'Every guest order waits on the POS until the cashier accepts it.',
  'Send every order to the POS': 'Guest orders are accepted like waiter orders. Only for places where staff watch every table.',
}
const checkLabel = (c) => ({ 'Confirm every order': 'Confirm every order', 'Send every order to the POS': 'Straight to the POS' }[c] || 'Confirm first order')

const dlg = reactive({ open: false, busy: false, f: {}, key: null })
function edit(o) {
  Object.assign(dlg, { open: true, key: null, f: {
    ...o,
    servepos_enable_guest_calling: !!o.servepos_enable_guest_calling,
    servepos_allow_legacy_qr: !!o.servepos_allow_legacy_qr,
    servepos_guest_order_check: o.servepos_guest_order_check || checks[0].value,
    servepos_guest_order_start_time: o.servepos_guest_order_start_time || '',
    servepos_guest_order_end_time: o.servepos_guest_order_end_time || '',
  } })
}
async function save(close, extra = {}) {
  dlg.busy = true
  const f = dlg.f
  const ok = await act(() => post('outlets.update_outlet', { name: f.name, data: {
    servepos_restaurant_display_name: f.servepos_restaurant_display_name || '',
    servepos_enable_guest_calling: f.servepos_enable_guest_calling ? 1 : 0,
    servepos_guest_order_check: f.servepos_guest_order_check,
    servepos_guest_order_start_time: f.servepos_guest_order_start_time || null,
    servepos_guest_order_end_time: f.servepos_guest_order_end_time || null,
    servepos_allow_legacy_qr: f.servepos_allow_legacy_qr ? 1 : 0,
    ...extra,
  } }), 'Saved')
  dlg.busy = false
  if (ok) { close(); list.reload() }
}
function toggleClosed(close) {
  const closing = !dlg.f.disabled
  dialog[closing ? 'danger' : 'confirm']({
    title: closing ? `Close ${dlg.f.name}?` : `Reopen ${dlg.f.name}?`,
    message: closing ? 'Its POS can no longer post sales and it leaves the reports’ outlet lists. Its history stays. You can reopen it later.' : 'Its POS can post sales again.',
    confirmLabel: closing ? 'Close outlet' : 'Reopen',
    onConfirm: () => save(close, { disabled: closing ? 1 : 0 }),
  })
}
function newKey(user) {
  dialog.danger({
    title: 'Make a new POS key?',
    message: `The key the POS uses now stops working at once. Type the new key into every POS of ${dlg.f.name}.`,
    confirmLabel: 'Make new key',
    onConfirm: async () => { dlg.key = await act(() => post('outlets.new_pos_key', { user })) },
  })
}
</script>
