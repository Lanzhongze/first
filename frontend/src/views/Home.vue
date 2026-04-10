<template>
  <div class="home">
    <div class="card section">
      <div class="toolbar">
        <div class="toolbar__group">
          <div class="toolbar__label">搜索</div>
          <el-input v-model="q" size="small" placeholder="按采购品名称搜索" clearable class="toolbar__input" />
          <el-button size="small" type="primary" plain @click="applyFilter">搜索</el-button>
        </div>

        <div class="toolbar__group">
          <div class="toolbar__label">状态</div>
          <el-select v-model="status" size="small" placeholder="全部" clearable class="toolbar__select">
            <el-option label="挂网中" value="挂网中" />
            <el-option label="挂网结束" value="挂网结束" />
            <el-option label="合同已签" value="合同已签" />
          </el-select>
          <el-button size="small" @click="clearStatus">显示全部</el-button>
        </div>

        <div class="toolbar__group">
          <div class="toolbar__label">排序</div>
          <el-button-group>
            <el-button size="small" :type="sortKey === 'created_at' ? 'primary' : 'default'" @click="toggleSort('created_at')">
              序号
            </el-button>
            <el-button size="small" :type="sortKey === 'sign_date' ? 'primary' : 'default'" @click="toggleSort('sign_date')">
              合同签订日期
            </el-button>
          </el-button-group>
          <el-button v-if="projectCode" size="small" @click="clearProjectCode">清除项目过滤</el-button>
        </div>

        <div class="toolbar__spacer" />
        <el-button size="small" type="primary" @click="onCreate">新建</el-button>
      </div>

      <el-table :data="pageRows" style="width: 100%" class="table">
        <el-table-column label="序号" width="70" align="center">
          <template #default="{ $index }">
            {{ (page - 1) * pageSize + $index + 1 }}
          </template>
        </el-table-column>

        <el-table-column label="项目代号" width="120" align="center">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="filterByProjectCode(row.project_code)">
              {{ row.project_code || '—' }}
            </el-link>
          </template>
        </el-table-column>

        <el-table-column label="采购品名称" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="goView(row)">
              {{ row.purchase_item_name || '（未填写采购品名称）' }}
            </el-link>
          </template>
        </el-table-column>

        <el-table-column label="合同签订日期" width="140" align="center">
          <template #default="{ row }">{{ row.sign_date || '—' }}</template>
        </el-table-column>

        <el-table-column label="合同额" width="120" align="right">
          <template #default="{ row }">{{ formatMoney(row.contract_amount) }}</template>
        </el-table-column>

        <el-table-column label="最终供方" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.final_supplier }}</template>
        </el-table-column>

        <el-table-column label="单位" width="90" align="center">
          <template #default="{ row }">{{ row.unit || '—' }}</template>
        </el-table-column>

        <el-table-column label="数量" width="90" align="center">
          <template #default="{ row }">{{ row.quantity ?? '—' }}</template>
        </el-table-column>

        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="tagType(row.status)" effect="light">{{ row.status }}</el-tag>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="120" align="center">
          <template #default="{ row }">
            <el-button size="small" type="primary" plain @click="goEdit(row)">编辑</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <div class="pager__info text-muted">共 {{ filtered.length }} 条，第 {{ page }} / {{ totalPages }} 页</div>
        <div class="pager__actions">
          <el-button size="small" :disabled="page <= 1" @click="page--">上一页</el-button>
          <el-button size="small" :disabled="page >= totalPages" @click="page++">下一页</el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useProjectsStore } from '@/stores/projects'

const router = useRouter()
const projectsStore = useProjectsStore()
projectsStore.ensureSeed()

const pageSize = 10
const q = ref('')
const qApplied = ref('')
const status = ref('')
const projectCode = ref('')
const sortKey = ref('created_at')
const sortDir = ref('asc') // asc | desc
const page = ref(1)

watch([status, projectCode], () => {
  page.value = 1
})

const rows = computed(() => {
  return projectsStore.items.map((p) => {
    projectsStore.setTenderStatusAuto(p)
    const first = p.purchase_items?.[0] || {}
    return {
      id: p.id,
      created_at: p.created_at,
      project_code: p.project_code,
      purchase_item_name: first.name,
      unit: first.unit,
      quantity: first.quantity,
      sign_date: p.contract?.sign_date || '',
      contract_amount: p.contract?.contract_amount,
      status: p.status,
      final_supplier: projectsStore.finalSupplierDisplay(p),
    }
  })
})

const filtered = computed(() => {
  const term = (qApplied.value || '').trim()
  return rows.value.filter((r) => {
    if (projectCode.value && r.project_code !== projectCode.value) return false
    if (status.value && r.status !== status.value) return false
    if (term && !String(r.purchase_item_name || '').includes(term)) return false
    return true
  })
})

const sorted = computed(() => {
  const list = [...filtered.value]
  const dir = sortDir.value === 'asc' ? 1 : -1
  list.sort((a, b) => {
    const av = sortKey.value === 'sign_date' ? (a.sign_date || '') : (a.created_at || '')
    const bv = sortKey.value === 'sign_date' ? (b.sign_date || '') : (b.created_at || '')
    if (av === bv) return 0
    return av > bv ? dir : -dir
  })
  return list
})

const totalPages = computed(() => Math.max(1, Math.ceil(sorted.value.length / pageSize)))
const pageRows = computed(() => sorted.value.slice((page.value - 1) * pageSize, page.value * pageSize))

function applyFilter() {
  qApplied.value = q.value
  page.value = 1
}

function clearStatus() {
  status.value = ''
}

function filterByProjectCode(code) {
  projectCode.value = code || ''
  page.value = 1
}

function clearProjectCode() {
  projectCode.value = ''
  page.value = 1
}

function toggleSort(key) {
  if (sortKey.value !== key) {
    sortKey.value = key
    sortDir.value = 'asc'
  } else {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  }
  page.value = 1
}

function onCreate() {
  router.push({ name: 'projectNewTender' })
}

function goView(row) {
  router.push({ name: 'projectView', params: { id: row.id } })
}

function goEdit(row) {
  router.push({ name: 'projectEdit', params: { id: row.id }, query: { tab: 'tender' } })
}

function formatMoney(v) {
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

function tagType(s) {
  if (s === '挂网中') return 'info'
  if (s === '挂网结束') return 'warning'
  if (s === '合同已签') return 'success'
  return 'default'
}
</script>

<style scoped lang="scss">
.section {
  padding: 16px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 10px 12px;
  border: 1px solid $border-color;
  border-radius: $radius-base;
  background: #fafafa;
  margin-bottom: 12px;
}

.toolbar__group {
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
}

.toolbar__label {
  font-size: 12px;
  color: $text-secondary;
}

.toolbar__input {
  width: 220px;
}

.toolbar__select {
  width: 140px;
}

.toolbar__spacer {
  flex: 1;
}

.table :deep(.el-button) {
  border-radius: $radius-base;
}

.pager {
  margin-top: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.pager__actions {
  display: flex;
  gap: 8px;
}
</style>

