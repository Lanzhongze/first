<template>
  <div class="shell">
    <aside class="side card">
      <div class="side__title">目录</div>
      <el-menu :default-active="activeTab" class="side__menu" @select="onSelect">
        <el-menu-item index="tender">挂网管理</el-menu-item>
        <el-menu-item index="contract">合同管理</el-menu-item>
        <el-menu-item index="witness">过程见证</el-menu-item>
        <el-menu-item index="acceptance">验收管理</el-menu-item>
        <el-menu-item index="payment">付款管理</el-menu-item>
      </el-menu>

      <div v-if="activeTab === 'tender'" class="anchors">
        <el-link :underline="false" @click="jump('#sec-basic')">基本信息</el-link>
        <el-link :underline="false" @click="jump('#sec-files')">文件</el-link>
        <el-link :underline="false" @click="jump('#sec-plan-tender')">挂网信息</el-link>
        <el-link :underline="false" @click="jump('#sec-result')">挂网结果</el-link>
      </div>
    </aside>

    <div class="main">
      <div v-if="readonly" class="ro card">
        <div class="ro__text">
          当前为只读浏览
          <el-link type="primary" :underline="false" @click="enterEdit">进入编辑</el-link>
        </div>
      </div>

      <div class="crumb card">
        <div class="crumb__left">
          <span class="crumb__name">{{ purchaseName }}</span>
          <span class="crumb__sep">›</span>
          <span class="crumb__tab">{{ tabTitle }}</span>
        </div>
        <div class="crumb__right">
          <el-button size="small" plain @click="back">返回列表</el-button>
        </div>
      </div>

      <div class="content card">
        <component :is="tabComp" :project="project" :readonly="readonly" @saved="onSaved" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useProjectsStore } from '@/stores/projects'

import TenderTab from '@/views/project/tabs/TenderTab.vue'
import ContractTab from '@/views/project/tabs/ContractTab.vue'
import AcceptanceTab from '@/views/project/tabs/AcceptanceTab.vue'
import WitnessTab from '@/views/project/tabs/WitnessTab.vue'
import PaymentTab from '@/views/project/tabs/PaymentTab.vue'

const route = useRoute()
const router = useRouter()
const projectsStore = useProjectsStore()

const readonly = computed(() => route.name === 'projectView')
const activeTab = computed(() => (route.query.tab ? String(route.query.tab) : 'tender'))

const project = computed(() => {
  const p = projectsStore.get(route.params.id)
  if (!p) return null
  projectsStore.setTenderStatusAuto(p)
  return p
})

const purchaseName = computed(() => project.value?.purchase_items?.[0]?.name || '（未填写采购品名称）')
const tabTitle = computed(() => {
  const m = {
    tender: '挂网管理',
    contract: '合同管理',
    witness: '过程见证',
    acceptance: '验收管理',
    payment: '付款管理',
  }
  return m[activeTab.value] || '挂网管理'
})

const tabComp = computed(() => {
  if (activeTab.value === 'contract') return ContractTab
  if (activeTab.value === 'witness') return WitnessTab
  if (activeTab.value === 'acceptance') return AcceptanceTab
  if (activeTab.value === 'payment') return PaymentTab
  return TenderTab
})

function onSelect(idx) {
  router.replace({ query: { ...route.query, tab: idx } })
}

function jump(hash) {
  const el = document.querySelector(hash)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function back() {
  router.push({ name: 'home' })
}

function enterEdit() {
  router.push({ name: 'projectEdit', params: { id: route.params.id }, query: { ...route.query } })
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

.side__title {
  font-size: 12px;
  color: $text-secondary;
  margin-bottom: 8px;
}

.side__menu {
  border-right: none;
}

.anchors {
  margin-top: 10px;
  display: grid;
  gap: 6px;
}

.main {
  min-width: 0;
  display: grid;
  gap: 12px;
}

.ro {
  padding: 10px 12px;
  border-left: 4px solid $brand;
}

.ro__text {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.crumb {
  position: sticky;
  top: 12px;
  z-index: 2;
  padding: 12px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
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
  padding: 14px 16px 16px;
}
</style>

