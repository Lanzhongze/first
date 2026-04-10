<template>
  <div class="shell">
    <aside class="side">
      <div class="brand">
        <div class="brand__name">采购管理</div>
        <div class="brand__desc">离线可用 · Vue3 + Element Plus</div>
      </div>

      <el-menu router :default-active="route.path" class="menu">
        <el-menu-item index="/">
          <el-icon><DataBoard /></el-icon>
          <span>工作台</span>
        </el-menu-item>
      </el-menu>
    </aside>

    <div class="main">
      <AppHeader title="采购管理系统" />
      <main class="content">
        <router-view v-slot="{ Component }">
          <el-skeleton v-if="pageLoading" :rows="6" animated />
          <component :is="Component" v-else />
        </router-view>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { DataBoard } from '@element-plus/icons-vue'
import AppHeader from '@/components/layout/AppHeader.vue'

const route = useRoute()
const pageLoading = ref(false)
let loadingTimer
watch(
  () => route.fullPath,
  () => {
    pageLoading.value = true
    clearTimeout(loadingTimer)
    loadingTimer = setTimeout(() => {
      pageLoading.value = false
    }, 220)
  },
  { immediate: true }
)
</script>

<style scoped lang="scss">
.shell {
  height: 100%;
  display: grid;
  grid-template-columns: 260px 1fr;
}

.side {
  background: $bg-surface;
  border-right: 1px solid $border-color;
  display: flex;
  flex-direction: column;
  position: sticky;
  top: 0;
  height: 100vh;
}

.brand {
  padding: 18px 16px;
  border-bottom: 1px solid $border-color;
}

.brand__name {
  font-weight: 700;
  letter-spacing: 0.2px;
}

.brand__desc {
  margin-top: 4px;
  font-size: 12px;
  color: $text-secondary;
}

.menu {
  border-right: none;
  --el-menu-active-color: #{$brand};
  --el-menu-hover-bg-color: #eef4ff;
  --el-menu-active-bg-color: #e8f3ff;
}

.main {
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.content {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 16px;
}
</style>

