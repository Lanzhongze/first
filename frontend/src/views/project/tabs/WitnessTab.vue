<template>
  <div v-if="local" class="wrap">
    <div class="toolbar">
      <el-button v-if="!readonly" @click="fillByTemplate">见证记录自动填充模板</el-button>
      <el-button v-if="!readonly" @click="addPoint">新增见证点</el-button>
      <el-button v-if="!readonly" type="primary" :loading="saving" @click="saveAll">批量保存</el-button>
    </div>

    <el-table :data="local.witness" style="width: 100%" table-layout="fixed">
      <el-table-column label="名称" min-width="180">
        <template #default="{ row }"><el-input v-model="row.name" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="见证时间" width="150">
        <template #default="{ row }"><el-date-picker v-model="row.time" type="date" value-format="YYYY-MM-DD" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="见证地点" width="140">
        <template #default="{ row }"><el-input v-model="row.place" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="类型" width="100">
        <template #default="{ row }">
          <el-select v-model="row.type" :disabled="readonly">
            <el-option label="R" value="R" />
            <el-option label="W" value="W" />
            <el-option label="H" value="H" />
          </el-select>
        </template>
      </el-table-column>
      <el-table-column label="状态描述" min-width="180">
        <template #default="{ row }"><el-input v-model="row.status_desc" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="见证结果" min-width="160">
        <template #default="{ row }"><el-input v-model="row.result" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="见证记录" min-width="200">
        <template #default="{ row }"><el-input v-model="row.record" :disabled="readonly" /></template>
      </el-table-column>
      <el-table-column label="见证问题" min-width="180">
        <template #default="{ row }"><el-input v-model="row.issue" :disabled="readonly" /></template>
      </el-table-column>
    </el-table>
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

watch(
  () => props.project,
  (p) => Object.assign(local, deepClone(p)),
  { deep: true, immediate: true }
)

function addPoint() {
  local.witness.push({ name: '', time: '', place: '', type: 'R', status_desc: '', result: '', record: '', issue: '' })
}

function fillByTemplate() {
  const points = local.warranty_file?.points || []
  if (!points.length) return
  local.witness = points.map((p, i) => ({
    name: p.content || `见证点${i + 1}`,
    time: '',
    place: '',
    type: p.method || 'R',
    status_desc: '',
    result: '',
    record: `${p.content || '质量控制点'}：待见证`,
    issue: '',
  }))
}

function saveAll() {
  saving.value = true
  try {
    projectsStore.saveProject(deepClone(local))
    emit('saved', '见证点已批量保存')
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
.toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
</style>

