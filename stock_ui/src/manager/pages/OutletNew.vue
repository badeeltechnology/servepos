<template>
  <Header title="Add outlet" back="/outlets" :subtitle="done ? 'Ready' : `Step ${step} of ${steps.length}`" />
  <div v-if="!opts" class="py-10"><LoadingText text="Loading…" /></div>
  <div v-else-if="!opts.can_add" class="px-5 pt-8"><Alert theme="amber" title="You cannot add outlets" description="Adding an outlet needs the System Manager or ServePOS Outlet Admin role. Ask your administrator." /></div>

  <!-- Done: what was made, and how to connect the POS -->
  <div v-else-if="done" class="mx-auto max-w-2xl space-y-5 px-4 pb-16 pt-6">
    <Alert theme="green" :title="`${done.pos_profile} is ready`" description="Everything below was created in ERPNext." />
    <ul class="space-y-1.5">
      <li v-for="(c, i) in done.created" :key="i" class="flex items-center gap-2 text-base">
        <span class="lucide-check size-4 text-ink-green-3" />
        <a v-if="c.name" :href="deskUrl(c)" target="_blank" class="underline decoration-outline-gray-3 underline-offset-2">{{ c.label }}: {{ c.name }}</a>
        <span v-else>{{ c.label }}</span>
      </li>
    </ul>
    <KeyCard v-if="done.api_key" :keys="done" />
    <div class="rounded-6 border border-outline-gray-2 p-4">
      <div class="text-base-semibold">Next</div>
      <ol class="mt-1 list-decimal space-y-1 pl-5 text-p-base text-ink-gray-7">
        <li>Install the desktop POS at the counter and connect it {{ done.api_key ? 'with the key above' : 'with the POS user’s API key' }}, then choose <b>{{ done.pos_profile }}</b>.</li>
        <li v-if="!copyFrom">Choose which menu items this outlet sells: Menu items › Where it is sold.</li>
        <li>Print the table QR codes: Tables and rooms › Print QR codes.</li>
      </ol>
      <div class="mt-3 flex flex-wrap gap-2">
        <Button label="Download the POS" icon-left="lucide-download" link="https://github.com/badeeltechnology/servepos-releases/releases/latest" />
        <Button label="Print QR codes" icon-left="lucide-qr-code" :route="{ name: 'qr', query: { branch: done.branch } }" />
        <Button variant="solid" label="All outlets" :route="{ name: 'outlets' }" />
      </div>
    </div>
  </div>

  <div v-else class="mx-auto max-w-2xl px-4 pb-24 pt-5">
    <ol class="mb-6 flex flex-wrap gap-1.5">
      <li v-for="(s, i) in steps" :key="s"><button type="button" :disabled="i + 1 > maxStep" class="rounded-full px-3 py-1 text-sm" :class="i + 1 === step ? 'bg-surface-gray-7 text-ink-white' : i + 1 <= maxStep ? 'bg-surface-gray-2 text-ink-gray-8' : 'bg-surface-gray-1 text-ink-gray-4'" @click="step = i + 1">{{ i + 1 }}. {{ s }}</button></li>
    </ol>

    <!-- 1. Outlet -->
    <section v-if="step === 1" class="space-y-4">
      <FormControl label="Outlet name" v-model="f.name" placeholder="Marina Cafe" autofocus />
      <p class="-mt-2 text-p-sm text-ink-gray-5">Cashiers and reports show this name. A branch with the same name gives it its own profit and loss.</p>
      <FormControl v-if="opts.companies.length > 1" type="select" label="Company" v-model="f.company" :options="opts.companies" @update:model-value="loadCompany" />
      <FormControl v-if="opts.outlets.length" type="select" label="Start from an existing outlet (optional)" v-model="copyFrom"
        :options="[{ label: 'Start empty', value: '' }, ...opts.outlets.filter((o) => !o.disabled).map((o) => ({ label: o.name, value: o.name }))]" />
      <p v-if="copyFrom" class="-mt-2 text-p-sm text-ink-gray-5">Copies {{ copyFrom }}’s settings, menu order, the items it sells and its guest menu settings.</p>
    </section>

    <!-- 2. Stock -->
    <section v-if="step === 2" class="space-y-3">
      <label class="flex items-start gap-3 rounded-6 border p-3" :class="wh.mode === 'new' ? 'border-outline-gray-4' : 'border-outline-gray-2'">
        <input type="radio" value="new" v-model="wh.mode" class="mt-1" />
        <span><span class="text-base-semibold">Its own warehouse (recommended)</span><span class="block text-p-sm text-ink-gray-6">Creates <b>{{ (f.name || 'Outlet') + ' - ' + opts.abbr }}</b>. The outlet sells from its own stock, so you can see what it has, used and is short of.</span></span>
      </label>
      <label class="flex items-start gap-3 rounded-6 border p-3" :class="wh.mode === 'existing' ? 'border-outline-gray-4' : 'border-outline-gray-2'">
        <input type="radio" value="existing" v-model="wh.mode" class="mt-1" />
        <span class="flex-1"><span class="text-base-semibold">A warehouse you already have</span><span class="block text-p-sm text-ink-gray-6">For a small place that keeps everything in one store.</span>
          <FormControl v-if="wh.mode === 'existing'" class="mt-2" type="select" v-model="wh.name" :options="[{ label: 'Choose…', value: '' }, ...opts.warehouses]" />
        </span>
      </label>
    </section>

    <!-- 3. Payments -->
    <section v-if="step === 3" class="space-y-3">
      <p class="text-p-sm text-ink-gray-6">The payment methods the cashier can choose, in this order. Each needs an account, so ERPNext knows where the money goes.</p>
      <div v-for="m in opts.payment_methods" :key="m.name" class="rounded-6 border border-outline-gray-2 p-3">
        <div class="flex items-center gap-3">
          <Checkbox :model-value="pay[m.name].on" @update:model-value="(v) => (pay[m.name].on = v)" :label="m.name" class="flex-1" />
          <label v-if="pay[m.name].on" class="flex items-center gap-1.5 text-sm text-ink-gray-6"><input type="radio" name="default-pay" :value="m.name" v-model="defaultPay" /> Default</label>
        </div>
        <div v-if="pay[m.name].on && !m.account" class="mt-2">
          <FormControl v-if="opts.can_manage_users" type="select" :label="`${m.name} has no account yet. It pays into:`" v-model="pay[m.name].account"
            :options="[{ label: 'Choose…', value: '' }, ...opts.accounts.map((a) => ({ label: a.name, value: a.name }))]" />
          <p v-else class="text-p-sm text-ink-red-4">{{ m.name }} has no account for this company. Ask your accountant to add one, or leave it out for now.</p>
        </div>
      </div>
      <FormControl v-if="opts.tax_templates.length" type="select" label="VAT (optional)" v-model="f.taxes_and_charges"
        :options="[{ label: 'No VAT', value: '' }, ...opts.tax_templates]" />
    </section>

    <!-- 4. Floor and guests -->
    <section v-if="step === 4" class="space-y-4">
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-4">
        <FormControl class="sm:col-span-2" label="Room" v-model="tables.room" />
        <FormControl label="Tables" type="number" v-model="tables.count" min="0" max="200" />
        <FormControl label="Named" v-model="tables.prefix" />
      </div>
      <p class="-mt-2 text-p-sm text-ink-gray-5">{{ tables.count > 0 ? `Makes ${tables.count} tables: ${tables.prefix}1, ${tables.prefix}2…` : 'No tables now; add them later in Tables and rooms.' }} Each table gets its own QR code with a secret key.</p>
      <label class="flex items-center justify-between text-base">Guests can order from the table QR code <Switch v-model="f.guest_ordering" /></label>
      <FormControl v-if="f.guest_ordering" type="select" label="Check guest orders" v-model="f.guest_order_check"
        :options="['Confirm the first order from each phone', 'Confirm every order', 'Send every order to the POS']" />
    </section>

    <!-- 5. People -->
    <section v-if="step === 5" class="space-y-4">
      <Alert v-if="!opts.can_manage_users" theme="blue" title="A System Manager finishes this step" description="Creating the POS user and giving people access change users and roles. The outlet is created now; ask a System Manager to add the POS user (Outlets › the outlet) or follow the guide." />
      <template v-else>
        <div class="space-y-2">
          <div class="text-base-semibold">The POS user</div>
          <p class="text-p-sm text-ink-gray-6">The desktop POS signs in to ERPNext as this user, with an API key. It gets the roles ServePOS Cashier and Accounts User and sees only this outlet.</p>
          <TabButtons v-model="pu.mode" :options="[{ label: 'Create one', value: 'new' }, { label: 'Use an existing one', value: 'existing' }, { label: 'Later', value: 'skip' }]" />
          <div v-if="pu.mode === 'new'" class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FormControl label="Email (does not need to receive mail)" v-model="pu.email" :placeholder="suggestedEmail" />
            <FormControl label="Name" v-model="pu.full_name" :placeholder="(f.name || 'Outlet') + ' POS'" />
          </div>
          <FormControl v-if="pu.mode === 'existing'" type="select" v-model="pu.name" :options="[{ label: 'Choose…', value: '' }, ...opts.pos_users.map((u) => ({ label: u.full_name ? `${u.full_name} (${u.name})` : u.name, value: u.name }))]" />
        </div>
        <div class="space-y-2">
          <div class="text-base-semibold">People for this outlet (optional)</div>
          <p class="text-p-sm text-ink-gray-6">Managers who already see every outlet keep seeing every outlet. Anyone else is limited to the outlets they are given.</p>
          <div v-for="(p, i) in people" :key="i" class="flex items-end gap-2">
            <FormControl class="flex-1" type="select" label="Person" v-model="p.user" :options="[{ label: 'Choose…', value: '' }, ...opts.people.map((u) => ({ label: u.full_name || u.name, value: u.name }))]" />
            <FormControl class="w-52" type="select" label="Role" v-model="p.role" :options="opts.access_roles" />
            <Button icon="lucide-x" variant="ghost" aria-label="Remove" @click="people.splice(i, 1)" />
          </div>
          <Button label="Add a person" icon-left="lucide-user-plus" @click="people.push({ user: '', role: 'ServePOS Supervisor' })" />
        </div>
      </template>
    </section>

    <!-- 6. Review -->
    <section v-if="step === 6" class="space-y-2">
      <div v-for="r in review" :key="r[0]" class="flex gap-3 border-b border-outline-gray-1 py-2 text-base">
        <span class="w-40 shrink-0 text-ink-gray-5">{{ r[0] }}</span><span>{{ r[1] }}</span>
      </div>
      <ErrorMessage v-if="error" class="pt-2" :message="error" />
    </section>

    <div class="mt-8 flex justify-between">
      <Button v-if="step > 1" label="Back" icon-left="lucide-arrow-left" @click="step--" />
      <span v-else />
      <Button v-if="step < steps.length" variant="solid" label="Next" icon-right="lucide-arrow-right" :disabled="!!blocker" :title="blocker" @click="next" />
      <Button v-else variant="solid" label="Create outlet" :loading="busy" @click="create" />
    </div>
    <p v-if="blocker" class="mt-2 text-right text-p-sm text-ink-gray-5">{{ blocker }}</p>
  </div>
</template>

<script setup>
import { computed, reactive, ref, onMounted } from 'vue'
import { Alert, Button, Checkbox, ErrorMessage, FormControl, LoadingText, Switch, TabButtons } from 'frappe-ui'
import Header from '../../components/Header.vue'
import KeyCard from '../components/KeyCard.vue'
import { get, post, getContext } from '../api'
import { state } from '../state'

const steps = ['Outlet', 'Stock', 'Payments', 'Floor', 'People', 'Review']
const step = ref(1), maxStep = ref(1), busy = ref(false), error = ref(''), done = ref(null)
const opts = ref(null)
const f = reactive({ name: '', company: '', taxes_and_charges: '', guest_ordering: true, guest_order_check: 'Confirm the first order from each phone' })
const copyFrom = ref('')
const wh = reactive({ mode: 'new', name: '' })
const pay = reactive({}), defaultPay = ref('')
const tables = reactive({ room: 'Main hall', count: 10, prefix: '' })
const pu = reactive({ mode: 'new', email: '', full_name: '', name: '' })
const people = reactive([])

async function loadCompany(company) {
  opts.value = await get('outlets.get_options', company ? { company } : {})
  f.company = opts.value.company
  for (const m of opts.value.payment_methods) pay[m.name] = { on: m.name === 'Cash' || (m.type === 'Cash' && !pay.Cash), account: '' }
  defaultPay.value = opts.value.payment_methods.find((m) => pay[m.name].on)?.name || ''
}
onMounted(() => loadCompany())

const slug = computed(() => (f.name || 'outlet').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''))
const suggestedEmail = computed(() => `pos.${slug.value}@${(window.location.hostname.split('.').slice(-2).join('.') || 'example.com')}`)
const initials = computed(() => (f.name || '').split(/\s+/).filter(Boolean).map((w) => w[0]).join('').slice(0, 3).toUpperCase())

const chosenPay = computed(() => (opts.value ? opts.value.payment_methods.filter((m) => pay[m.name]?.on) : []))
const blocker = computed(() => {
  if (step.value === 1 && !f.name.trim()) return 'Give the outlet a name'
  if (step.value === 1 && opts.value.outlets.some((o) => o.name.toLowerCase() === f.name.trim().toLowerCase())) return 'An outlet with this name already exists'
  if (step.value === 2 && wh.mode === 'existing' && !wh.name) return 'Choose the warehouse'
  if (step.value === 3 && !chosenPay.value.length) return 'Choose at least one payment method'
  if (step.value === 3 && chosenPay.value.some((m) => !m.account && !pay[m.name].account)) return 'Every payment method needs an account'
  if (step.value === 5 && opts.value.can_manage_users && pu.mode === 'existing' && !pu.name) return 'Choose the POS user'
  if (step.value === 5 && people.some((p) => !p.user)) return 'Choose a person, or remove the empty row'
  return ''
})
function next() {
  if (step.value === 1 && !tables.prefix) tables.prefix = (initials.value || 'T') + '-'
  step.value++
  maxStep.value = Math.max(maxStep.value, step.value)
}

const review = computed(() => [
  ['Outlet', `${f.name} (${f.company})`],
  ['Branch', f.name],
  ['Warehouse', wh.mode === 'new' ? `${f.name} - ${opts.value.abbr} (new)` : wh.name],
  ['Start from', copyFrom.value || 'Empty'],
  ['Payments', chosenPay.value.map((m) => m.name + (m.name === defaultPay.value ? ' (default)' : '')).join(', ')],
  ['VAT', f.taxes_and_charges || 'None'],
  ['Tables', tables.count > 0 ? `${tables.count} in ${tables.room}, ${tables.prefix}1…` : 'None yet'],
  ['Guest QR orders', f.guest_ordering ? f.guest_order_check : 'Off'],
  ['POS user', !opts.value.can_manage_users || pu.mode === 'skip' ? 'Later' : pu.mode === 'new' ? `${pu.email || suggestedEmail.value} (new, with an API key)` : pu.name],
  ['People', people.length ? people.map((p) => `${p.user} as ${p.role}`).join(', ') : 'None'],
])

async function create() {
  busy.value = true
  error.value = ''
  try {
    done.value = await post('outlets.create_outlet', { data: {
      name: f.name.trim(),
      company: f.company,
      copy_from: copyFrom.value || null,
      warehouse: { mode: wh.mode, name: wh.name },
      payments: chosenPay.value.map((m) => ({ mode_of_payment: m.name, default: m.name === defaultPay.value ? 1 : 0, account: pay[m.name].account || '' })),
      taxes_and_charges: f.taxes_and_charges || null,
      guest_ordering: f.guest_ordering ? 1 : 0,
      guest_order_check: f.guest_order_check,
      tables: { room: tables.room, count: Number(tables.count) || 0, prefix: tables.prefix },
      pos_user: opts.value.can_manage_users ? { mode: pu.mode, email: pu.email || suggestedEmail.value, full_name: pu.full_name, name: pu.name } : { mode: 'skip' },
      people: opts.value.can_manage_users ? people.filter((p) => p.user) : [],
    } })
    // the new outlet shows in the outlet pickers (a full reload would leave this screen)
    getContext().then((ctx) => { if (ctx) state.ctx.profiles = ctx.profiles }).catch(() => {})
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
function deskUrl(c) {
  return `/app/${c.doctype.toLowerCase().replace(/ /g, '-')}/${encodeURIComponent(c.name)}`
}
</script>
