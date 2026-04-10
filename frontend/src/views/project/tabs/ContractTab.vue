<template>
  <div v-if="local" class="wrap">
    <div class="sec">
      <div class="sec__title">新建 / 编辑合同</div>

      <el-form ref="formRef" :model="local.contract" label-width="140px" :disabled="readonly" class="form">
        <div class="grid2">
          <el-form-item label="合同额" required>
            <el-input-number v-model="local.contract.contract_amount" :min="0" :precision="2" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="审定价">
            <el-input-number v-model="local.contract.approved_amount" :min="0" :precision="2" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="合同签订日期" required>
            <el-date-picker v-model="local.contract.sign_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
          <el-form-item label="付款方式">
            <el-select v-model="local.contract.payment_mode" style="width: 100%">
              <el-option label="按比例支付" value="按比例支付" />
              <el-option label="按金额支付" value="按金额支付" />
            </el-select>
          </el-form-item>
        </div>

        <div class="nodes">
          <div class="nodes__head">
            <div class="nodes__title">付款节点</div>
            <div class="nodes__hint text-muted">
              <template v-if="local.contract.payment_mode === '按比例支付'">金额按 合同额 × 比例% 实时计算</template>
              <template v-else>金额由用户逐行填写</template>
            </div>
          </div>

          <el-table :data="nodesRows" style="width: 100%" class="nodes__table" table-layout="fixed">
            <el-table-column label="节点" min-width="180" align="center">
              <template #default="{ row }">
                <el-input v-model="row.label" :disabled="readonly" />
              </template>
            </el-table-column>

            <el-table-column v-if="local.contract.payment_mode === '按比例支付'" label="比例%" width="120" align="center">
              <template #default="{ row }">
                <el-input-number v-model="row.ratio" :disabled="readonly" :min="0" :max="100" :step="5" controls-position="right" style="width: 100%" />
              </template>
            </el-table-column>

            <el-table-column label="金额" width="160" align="center">
              <template #default="{ row }">
                <div v-if="local.contract.payment_mode === '按比例支付'" class="amt">{{ calcAmount(row) }}</div>
                <el-input-number
                  v-else
                  v-model="row.amount"
                  :disabled="readonly"
                  :min="0"
                  :precision="2"
                  controls-position="right"
                  style="width: 100%"
                />
              </template>
            </el-table-column>

            <el-table-column v-if="!readonly" label="操作" width="100" align="center">
              <template #default="{ $index }">
                <el-button link type="primary" @click="insertNode($index)">+</el-button>
                <el-button link type="danger" :disabled="nodesRows.length <= 1" @click="removeNode($index)">-</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <div class="actions">
          <el-button v-if="!readonly" type="primary" :loading="saving" @click="saveAndSign">保存合同并更新状态为「合同已签」</el-button>
          <el-button v-if="!readonly" plain :loading="saving" @click="saveOnly">仅保存</el-button>
        </div>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useProjectsStore } from '@/stores/projects'
import { deepClone } from '@/utils/clone'

const props = defineProps({
  project: { type: Object, required: true },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['saved'])

const formRef = ref()
const saving = ref(false)
const projectsStore = useProjectsStore()

const local = reactive(deepClone(props.project))

watch(
  () => props.project,
  (p) => {
    if (!p) return
    Object.assign(local, deepClone(p))
  },
  { deep: true }
)

const nodesRows = computed(() => local.contract.payment_nodes || [])

function calcAmount(row) {
  const total = Number(local.contract.contract_amount)
  const ratio = Number(row.ratio)
  if (!Number.isFinite(total) || !Number.isFinite(ratio)) return '—'
  return (total * (ratio / 100)).toFixed(2)
}

function ensureNodes() {
  if (!Array.isArray(local.contract.payment_nodes) || local.contract.payment_nodes.length === 0) {
    local.contract.payment_nodes = [{ label: '预付款', ratio: 30, amount: null }]
  }
}

watch(
  () => local.contract.payment_mode,
  (m) => {
    ensureNodes()
    if (m === '按比例支付') {
      for (const n of local.contract.payment_nodes) {
        if (typeof n.ratio !== 'number') n.ratio = Number.isFinite(Number(n.ratio)) ? Number(n.ratio) : 5
        n.amount = null
      }
      if (local.contract.payment_nodes.length === 1) {
        local.contract.payment_nodes[0].label ||= '预付款'
        local.contract.payment_nodes[0].ratio = Number.isFinite(Number(local.contract.payment_nodes[0].ratio)) ? Number(local.contract.payment_nodes[0].ratio) : 30
      }
    } else {
      for (const n of local.contract.payment_nodes) {
        n.ratio = null
        if (n.amount === undefined) n.amount = null
      }
    }
  },
  { immediate: true }
)

function insertNode(i) {
  ensureNodes()
  const def = local.contract.payment_mode === '按比例支付' ? { label: '', ratio: 5, amount: null } : { label: '', ratio: null, amount: null }
  local.contract.payment_nodes.splice(i + 1, 0, def)
}

function removeNode(i) {
  if (local.contract.payment_nodes.length <= 1) return
  local.contract.payment_nodes.splice(i, 1)
}

function validateBasic() {
  const amt = Number(local.contract.contract_amount)
  if (!Number.isFinite(amt) || amt <= 0) throw new Error('合同额须大于 0')
  if (!local.contract.sign_date) throw new Error('请选择合同签订日期')
}

function syncPaymentNodesToProject() {
  local.payment.nodes = local.contract.payment_nodes.map((n) => ({
    label: n.label,
    ratio: local.contract.payment_mode === '按比例支付' ? Number(n.ratio) : null,
    amount:
      local.contract.payment_mode === '按比例支付'
        ? Number(local.contract.contract_amount) * (Number(n.ratio) / 100)
        : Number(n.amount),
    pay_date: '',
    reimburse_date: '',
  }))
}

async function saveOnly() {
  saving.value = true
  try {
    validateBasic()
    ensureNodes()
    syncPaymentNodesToProject()
    projectsStore.saveProject(deepClone(local))
    emit('saved', '合同已保存')
  } catch (e) {
    ElMessage.error(e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function saveAndSign() {
  saving.value = true
  try {
    validateBasic()
    ensureNodes()
    syncPaymentNodesToProject()
    projectsStore.updateStatusToContractSigned(local)
    projectsStore.saveProject(deepClone(local))
    emit('saved', '合同已签')
  } catch (e) {
    ElMessage.error(e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.sec__title {
  font-weight: 800;
  margin-bottom: 10px;
}

.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 18px;
}

.nodes {
  margin-top: 12px;
}

.nodes__head {
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 8px;
}

.nodes__title {
  font-weight: 700;
}

.amt {
  font-variant-numeric: tabular-nums;
}

.actions {
  margin-top: 14px;
  display: flex;
  gap: 10px;
}

@media (max-width: 960px) {
  .grid2 {
    grid-template-columns: 1fr;
  }
}
</style>
