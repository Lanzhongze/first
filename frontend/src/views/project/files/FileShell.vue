<template>
  <div class="shell">
    <aside class="side card">
      <el-button plain size="small" @click="back">{{ backText }}</el-button>
    </aside>

    <div class="main">
      <div class="card crumb">
        <div class="crumb__left">
          <span class="crumb__name">{{ purchaseName }}</span>
          <span class="crumb__sep">›</span>
          <span class="crumb__tab">{{ fileTitle }}</span>
        </div>
      </div>

      <div class="card content">
        <component :is="comp" :project-id="String(route.params.id)" :readonly="readonly" :from="from" :kind="kind" @saved="onSaved" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useProjectsStore } from '@/stores/projects'
import { ElMessage } from 'element-plus'

import WarrantyFile from '@/views/project/files/WarrantyFile.vue'
import PlaceholderFile from '@/views/project/files/PlaceholderFile.vue'

const route = useRoute()
const router = useRouter()
const projectsStore = useProjectsStore()

const kind = computed(() => String(route.params.kind || ''))
const from = computed(() => String(route.query.from || 'tender'))
const readonly = computed(() => String(route.query.ro || '') === '1')

const project = computed(() => projectsStore.get(route.params.id))
const purchaseName = computed(() => project.value?.purchase_items?.[0]?.name || '（未填写采购品名称）')

const comp = computed(() => {
  if (kind.value === 'warranty') return WarrantyFile
  return PlaceholderFile
})

const fileTitle = computed(() => {
  const m = { tech: '技术协议', warranty: '质保协议', safety: '安全协议', security: '保密协议', criteria: '验收准则' }
  return m[kind.value] || '文件'
})

const backText = computed(() => (from.value === 'contract' ? '返回合同管理' : '返回挂网管理'))

function back() {
  if (from.value === 'contract') {
    router.push({ name: readonly.value ? 'projectView' : 'projectEdit', params: { id: route.params.id }, query: { tab: 'contract' } })
  } else {
    router.push({ name: readonly.value ? 'projectView' : 'projectEdit', params: { id: route.params.id }, query: { tab: 'tender' } })
  }
}

function onSaved(msg = '已保存') {
  ElMessage.success(msg)
}
</script>

<style scoped lang="scss">
.shell {
  display: grid;
  grid-template-columns: 160px 1fr;
  gap: 12px;
  align-items: start;
}

.side {
  position: sticky;
  top: 12px;
  padding: 12px;
}

.main {
  min-width: 0;
  display: grid;
  gap: 12px;
}

.crumb {
  position: sticky;
  top: 12px;
  z-index: 2;
  padding: 12px 14px;
}

.crumb__left {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.crumb__name {
  font-size: 18px;
  font-weight: 800;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.crumb__sep {
  font-size: 20px;
  color: $text-secondary;
}

.crumb__tab {
  font-size: 18px;
  font-weight: 700;
}

.content {
  padding: 16px;
  min-height: 240px;
}
</style>

