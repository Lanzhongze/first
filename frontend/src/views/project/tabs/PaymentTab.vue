<template>
  <div v-if="local" class="wrap">
    <el-alert
      v-if="!local.payment.nodes?.length"
      type="warning"
      :closable="false"
      show-icon
      title="尚未保存过合同侧付款节点，请先在“合同管理”保存。"
    />

    <el-table v-else :data="local.payment.nodes" style="width: 100%" table-layout="fixed">
      <el-table-column label="节点" min-width="180"><template #default="{ row }">{{ row.label }}</template></el-table-column>
      <el-table-column v-if="local.contract.payment_mode === '按比例支付'" label="比例%" width="100" align="center">
        <template #default="{ row }">{{ row.ratio ?? '—' }}</template>
      </el-table-column>
      <el-table-column label="金额" width="140" align="right">
        <template #default="{ row }">{{ fmt(row.amount) }}</template>
      </el-table-column>
      <el-table-column label="支付日期" width="170">
        <template #default="{ row }"><el-date-picker v-model="row.pay_date" type="date" value-format="YYYY-MM-DD" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="报销日期" width="170">
        <template #default="{ row }"><el-date-picker v-model="row.reimburse_date" type="date" value-format="YYYY-MM-DD" :disabled="readonly" /></template>
      </el-table-column>
    </el-table>

    <div class="quick" v-if="!readonly">
      <el-button @click="fillToday('pay')">支付日期一键填充今天</el-button>
      <el-button @click="fillToday('reimburse')">报销日期一键填充今天</el-button>
    </div>

    <div class="card account">
      <div class="account__title">账户信息</div>
      <el-form :model="local.payment" label-width="120px" :disabled="readonly">
        <el-form-item label="开户行"><el-input v-model="local.payment.bank_name" /></el-form-item>
        <el-form-item label="账号">
          <el-input v-model="local.payment.bank_account" :type="showSensitive ? 'text' : 'password'" show-password />
        </el-form-item>
        <el-form-item label="联行号">
          <el-input v-model="local.payment.bank_no" :type="showSensitive ? 'text' : 'password'" show-password />
        </el-form-item>
      </el-form>
      <el-switch v-model="showSensitive" active-text="显示敏感信息" inactive-text="隐藏敏感信息" />
    </div>

    <div v-if="!readonly" class="saveDock">
      <el-button type="primary" :loading="saving" @click="save">保存</el-button>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useProjectsStore } from '@/stores/projects'
import { deepClone } from '@/utils/clone'

const props = defineProps({
  project: { type: Object, required: true },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['saved'])
const projectsStore = useProjectsStore()
const local = reactive(deepClone(props.project))
const saving = ref(false)
const showSensitive = ref(false)

watch(
  () => props.project,
  (p) => Object.assign(local, deepClone(p)),
  { deep: true, immediate: true }
)

function fmt(v) {
  const n = Number(v)
  return Number.isFinite(n) ? n.toLocaleString('zh-CN', { maximumFractionDigits: 2 }) : '—'
}

function fillToday(type) {
  const d = new Date().toISOString().slice(0, 10)
  for (const n of local.payment.nodes || []) {
    if (type === 'pay') n.pay_date = d
    else n.reimburse_date = d
  }
}

function save() {
  saving.value = true
  try {
    projectsStore.saveProject(deepClone(local))
    emit('saved', '付款信息已保存')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.wrap {
  min-height: 120px;
}
.quick {
  margin-top: 10px;
  display: flex;
  gap: 8px;
}
.account {
  margin-top: 12px;
  padding: 12px;
}
.account__title {
  font-weight: 700;
  margin-bottom: 10px;
}
.saveDock {
  position: fixed;
  left: 16px;
  bottom: 16px;
}
</style>

