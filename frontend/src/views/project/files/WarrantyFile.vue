<template>
  <div v-if="p" class="wrap">
    <div class="sec">
      <div class="sec__title">质保协议</div>
      <el-form :model="local" label-width="140px" :disabled="readonly" class="form">
        <div class="grid2">
          <el-form-item label="质保开始节点">
            <el-radio-group v-model="local.start_node">
              <el-radio label="入所验收" />
              <el-radio label="安装调试验收" />
            </el-radio-group>
          </el-form-item>
          <el-form-item label="质保期限（年）">
            <el-input-number v-model="local.years" :min="0" controls-position="right" />
          </el-form-item>
        </div>
      </el-form>
    </div>

    <div class="sec">
      <div class="sec__title">质量控制点明细</div>
      <el-table :data="local.points" style="width: 100%" table-layout="fixed">
        <el-table-column label="序号" width="70" align="center">
          <template #default="{ $index }">{{ $index + 1 }}</template>
        </el-table-column>
        <el-table-column label="零部件图号" width="140">
          <template #default="{ row }">
            <el-input v-model="row.part_no" :disabled="readonly" />
          </template>
        </el-table-column>
        <el-table-column label="零部件名称" width="160">
          <template #default="{ row }">
            <el-input v-model="row.part_name" :disabled="readonly" />
          </template>
        </el-table-column>
        <el-table-column label="数量" width="90" align="center">
          <template #default="{ row }">
            <el-input-number v-model="row.qty" :disabled="readonly" :min="1" controls-position="right" style="width: 100%" />
          </template>
        </el-table-column>
        <el-table-column label="质量特性" width="110" align="center">
          <template #default="{ row }">
            <el-select v-model="row.feature" :disabled="readonly" style="width: 100%">
              <el-option label="关键" value="关键" />
              <el-option label="重要" value="重要" />
              <el-option label="一般" value="一般" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="控制内容" min-width="220">
          <template #default="{ row }">
            <el-input v-model="row.content" :disabled="readonly" />
          </template>
        </el-table-column>
        <el-table-column label="控制方式" width="110" align="center">
          <template #default="{ row }">
            <el-select v-model="row.method" :disabled="readonly" style="width: 100%">
              <el-option label="H" value="H" />
              <el-option label="W" value="W" />
              <el-option label="R" value="R" />
            </el-select>
          </template>
        </el-table-column>
      </el-table>

      <div v-if="!readonly" class="rowActions">
        <el-button size="small" @click="add">新增</el-button>
        <el-button size="small" type="danger" plain :disabled="local.points.length <= 1" @click="del">删除末行</el-button>
      </div>
    </div>

    <div v-if="!readonly" class="actions">
      <el-button type="primary" :loading="saving" @click="save">保存质保协议</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useProjectsStore } from '@/stores/projects'
import { deepClone } from '@/utils/clone'

const props = defineProps({
  projectId: { type: String, required: true },
  readonly: { type: Boolean, default: false },
  from: { type: String, default: 'tender' },
  kind: { type: String, default: 'warranty' },
})
const emit = defineEmits(['saved'])

const saving = ref(false)
const projectsStore = useProjectsStore()

const p = computed(() => projectsStore.get(props.projectId))

const local = reactive({
  start_node: '入所验收',
  years: 1,
  points: [{ part_no: '', part_name: '', qty: 1, feature: '一般', content: '', method: 'R' }],
})

watch(
  () => p.value,
  (v) => {
    const src = v?.warranty_file
    if (!src) return
    local.start_node = src.start_node || '入所验收'
    local.years = Number(src.years) || 0
    local.points = Array.isArray(src.points) && src.points.length ? deepClone(src.points) : local.points
  },
  { immediate: true }
)

function add() {
  local.points.push({ part_no: '', part_name: '', qty: 1, feature: '一般', content: '', method: 'R' })
}

function del() {
  if (local.points.length <= 1) return
  local.points.pop()
}

function syncToWitness(project) {
  const pts = local.points
  if (!Array.isArray(project.witness)) project.witness = []
  for (let i = 0; i < pts.length; i++) {
    const src = pts[i]
    if (!project.witness[i]) project.witness[i] = { name: '', time: '', place: '', type: 'R', status_desc: '', result: '', record: '', issue: '' }
    if (!project.witness[i].name) project.witness[i].name = src.content || ''
    if (!project.witness[i].type) project.witness[i].type = src.method || 'R'
  }
}

async function save() {
  if (!p.value) return
  saving.value = true
  try {
    const next = deepClone(p.value)
    next.warranty_file = {
      start_node: local.start_node,
      years: Number(local.years) || 0,
      points: deepClone(local.points),
    }
    syncToWitness(next)
    projectsStore.saveProject(next)
    emit('saved', '质保协议已保存')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.sec {
  padding-bottom: 14px;
  border-bottom: 1px solid $border-color;
  margin-bottom: 14px;
}

.sec__title {
  font-weight: 800;
  margin-bottom: 10px;
}

.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 18px;
}

.rowActions {
  margin-top: 10px;
  display: flex;
  gap: 10px;
}

.actions {
  margin-top: 12px;
}

@media (max-width: 960px) {
  .grid2 {
    grid-template-columns: 1fr;
  }
}
</style>

