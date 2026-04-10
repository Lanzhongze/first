import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import http from '@/api/http'

let loadPromise = null

function parseEcomSubject(text) {
  const s = String(text || '')
  const full = s.match(/（([^）]*)）/)
  if (full) return full[1] ?? ''
  const half = s.match(/\(([^)]*)\)/)
  if (half) return half[1] ?? ''
  return ''
}

export const useProjectsStore = defineStore('projects', () => {
  const items = ref([])

  const byId = computed(() => {
    const map = new Map()
    for (const p of items.value) map.set(String(p.id), p)
    return map
  })

  async function loadAll(force = false) {
    if (loadPromise && !force) return loadPromise
    loadPromise = http
      .get('/api/vue/projects')
      .then((res) => {
        items.value = Array.isArray(res.data?.items) ? res.data.items : []
      })
      .finally(() => {
        loadPromise = null
      })
    return loadPromise
  }

  async function ensureSeed() {
    if (items.value.length) return
    await loadAll()
  }

  async function create(payload = {}) {
    const res = await http.post('/api/vue/projects', payload)
    const p = res.data?.item
    if (p) items.value.unshift(p)
    return p
  }

  function get(id) {
    return byId.value.get(String(id)) || null
  }

  async function update(id, patch) {
    const idx = items.value.findIndex((p) => String(p.id) === String(id))
    if (idx < 0) return null
    const next = { ...items.value[idx], ...patch }
    items.value[idx] = next
    return saveProject(next)
  }

  async function saveProject(p) {
    const idx = items.value.findIndex((x) => String(x.id) === String(p.id))
    if (idx >= 0) items.value[idx] = p
    else items.value.unshift(p)
    const res = await http.put(`/api/vue/projects/${p.id}`, p)
    const saved = res.data?.item
    if (saved) {
      const i2 = items.value.findIndex((x) => String(x.id) === String(saved.id))
      if (i2 >= 0) items.value[i2] = saved
      else items.value.unshift(saved)
    }
    return saved || p
  }

  function setTenderStatusAuto(p) {
    const end = p?.tender?.tender_end_date
    if (!end) return
    const today = new Date()
    const endDate = new Date(`${end}T00:00:00`)
    if (!Number.isNaN(endDate.getTime()) && endDate <= today && p.status === '挂网中') {
      p.status = '挂网结束'
    }
  }

  function finalSupplierDisplay(p) {
    if (!p) return '—'
    if (p.tender?.purchase_method === '网超') {
      const subject = parseEcomSubject(p.tender?.ecom?.supplier_text)
      return `网超（${subject}）`
    }
    return p.tender?.final_supplier_name || '—'
  }

  function updateStatusToContractSigned(p) {
    p.status = '合同已签'
  }

  return {
    items,
    loadAll,
    ensureSeed,
    create,
    get,
    update,
    saveProject,
    setTenderStatusAuto,
    finalSupplierDisplay,
    updateStatusToContractSigned,
  }
})

