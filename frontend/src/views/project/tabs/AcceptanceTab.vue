<template>
  <div v-if="local" class="wrap">
    <el-steps :active="currentIdx" finish-status="success" align-center class="steps">
      <el-step
        v-for="(s, i) in stepList"
        :key="s.key"
        :title="s.label"
        :description="s.done ? '完成' : i === currentIdx ? '当前' : '待办'"
        @click="onStepClick(i)"
      />
    </el-steps>

    <div class="card panel">
      <div class="panel__title">{{ currentStep.label }}</div>

      <el-form :model="local.acceptance[currentStep.key]" label-width="140px" :disabled="readonly || isPendingStep" class="form">
        <template v-if="currentStep.key === 'source'">
          <el-form-item label="验收时间" required><el-date-picker v-model="local.acceptance.source.date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="验收地点"><el-input v-model="local.acceptance.source.place" /></el-form-item>
          <el-form-item label="源地验收单号"><el-input v-model="local.acceptance.source.no" /></el-form-item>
        </template>
        <template v-else-if="currentStep.key === 'arrival'">
          <el-form-item label="验收时间" required><el-date-picker v-model="local.acceptance.arrival.date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
        </template>
        <template v-else-if="currentStep.key === 'inhouse'">
          <el-form-item label="验收时间" required><el-date-picker v-model="local.acceptance.inhouse.date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="验收地点"><el-input v-model="local.acceptance.inhouse.place" /></el-form-item>
          <el-form-item label="检验记录"><el-input v-model="local.acceptance.inhouse.record" type="textarea" :rows="2" /></el-form-item>
          <el-form-item label="文件资料"><el-input v-model="local.acceptance.inhouse.files" /></el-form-item>
          <el-form-item label="检验结论"><el-input v-model="local.acceptance.inhouse.conclusion" /></el-form-item>
          <el-form-item label="入所验收单号"><el-input v-model="local.acceptance.inhouse.no" /></el-form-item>
        </template>
        <template v-else-if="currentStep.key === 'install'">
          <el-form-item label="验收时间" required><el-date-picker v-model="local.acceptance.install.date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="验收地点"><el-input v-model="local.acceptance.install.place" /></el-form-item>
          <el-form-item label="使用部门"><el-input v-model="local.acceptance.install.dept" /></el-form-item>
          <el-form-item label="设备状态"><el-input v-model="local.acceptance.install.device_status" /></el-form-item>
          <el-form-item label="验收依据"><el-input v-model="local.acceptance.install.basis" /></el-form-item>
          <el-form-item label="检验记录"><el-input v-model="local.acceptance.install.record" /></el-form-item>
          <el-form-item label="检验结论"><el-input v-model="local.acceptance.install.conclusion" /></el-form-item>
          <el-form-item label="安装调试验收单号"><el-input v-model="local.acceptance.install.no" /></el-form-item>
        </template>
        <template v-else>
          <el-form-item label="使用部门"><el-input v-model="local.acceptance.warranty.dept" /></el-form-item>
          <el-form-item label="质保到期验收单号"><el-input v-model="local.acceptance.warranty.no" /></el-form-item>
        </template>
      </el-form>

      <div v-if="!readonly && !isPendingStep" class="actions">
        <el-button :loading="saving" @click="saveCurrent(false)">保存</el-button>
        <el-button type="primary" :loading="saving" @click="nextStep">下一步</el-button>
        <el-button v-if="isAdmin && currentIdx > 0" plain @click="prevStep">回退</el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useProjectsStore } from '@/stores/projects'
import { useUserStore } from '@/stores/user'
import { deepClone } from '@/utils/clone'

const props = defineProps({
  project: { type: Object, required: true },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['saved'])

const projectsStore = useProjectsStore()
const userStore = useUserStore()
const isAdmin = computed(() => userStore.isAdmin)
const saving = ref(false)
const activeKey = ref('inhouse')
const local = reactive(deepClone(props.project))

watch(
  () => props.project,
  (p) => {
    Object.assign(local, deepClone(p))
    activeKey.value = currentKeyByRule(local)
  },
  { deep: true, immediate: true }
)

const stepList = computed(() => {
  const m = local.tender.accept_methods || {}
  const arr = []
  if (m.source) arr.push({ key: 'source', label: '源地验收', done: !!local.acceptance.source.done })
  if (m.arrival) arr.push({ key: 'arrival', label: '到货验收', done: !!local.acceptance.arrival.done })
  if (m.inhouse) arr.push({ key: 'inhouse', label: '入所验收', done: !!local.acceptance.inhouse.done })
  if (m.install) arr.push({ key: 'install', label: '安装调试验收', done: !!local.acceptance.install.done })
  if (m.warranty) arr.push({ key: 'warranty', label: '质保到期验收', done: !!local.acceptance.warranty.done })
  return arr
})
const currentIdx = computed(() => Math.max(0, stepList.value.findIndex((x) => x.key === activeKey.value)))
const currentStep = computed(() => stepList.value[currentIdx.value] || { key: 'inhouse', label: '入所验收', done: false })
const firstUndoneIdx = computed(() => {
  const idx = stepList.value.findIndex((x) => !x.done)
  return idx < 0 ? stepList.value.length - 1 : idx
})
const isPendingStep = computed(() => currentIdx.value > firstUndoneIdx.value)

function currentKeyByRule(p) {
  const list = []
  const m = p.tender.accept_methods || {}
  if (m.source) list.push({ key: 'source', done: !!p.acceptance.source.done })
  if (m.arrival) list.push({ key: 'arrival', done: !!p.acceptance.arrival.done })
  if (m.inhouse) list.push({ key: 'inhouse', done: !!p.acceptance.inhouse.done })
  if (m.install) list.push({ key: 'install', done: !!p.acceptance.install.done })
  if (m.warranty) list.push({ key: 'warranty', done: !!p.acceptance.warranty.done })
  const firstUndone = list.find((x) => !x.done)
  return firstUndone?.key || list[list.length - 1]?.key || 'inhouse'
}

function onStepClick(i) {
  activeKey.value = stepList.value[i].key
}

function validateCurrent() {
  const k = currentStep.value.key
  if ((k === 'source' || k === 'arrival' || k === 'inhouse' || k === 'install') && !local.acceptance[k].date) {
    throw new Error('请先填写验收时间')
  }
}

async function saveCurrent(markDone) {
  saving.value = true
  try {
    validateCurrent()
    if (markDone) local.acceptance[currentStep.value.key].done = true
    projectsStore.saveProject(deepClone(local))
    emit('saved', '验收信息已保存')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
    throw e
  } finally {
    saving.value = false
  }
}

async function nextStep() {
  try {
    await ElMessageBox.confirm('请确认填写准确无误，进入下一步后不可编辑。', '确认进入下一步', { type: 'warning' })
  } catch {
    return
  }
  try {
    await saveCurrent(true)
    if (currentIdx.value < stepList.value.length - 1) activeKey.value = stepList.value[currentIdx.value + 1].key
  } catch {}
}

function prevStep() {
  if (currentIdx.value > 0) activeKey.value = stepList.value[currentIdx.value - 1].key
}
</script>

<style scoped lang="scss">
.wrap {
  min-height: 120px;
}
.steps {
  margin-bottom: 12px;
}
.panel {
  padding: 14px;
}
.panel__title {
  font-weight: 700;
  margin-bottom: 10px;
}
.actions {
  margin-top: 10px;
  display: flex;
  gap: 10px;
}
</style>

