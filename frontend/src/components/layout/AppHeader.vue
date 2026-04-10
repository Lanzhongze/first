<template>
  <header class="app-header">
    <div class="app-header__left">
      <span class="app-header__title">{{ title }}</span>
    </div>
    <div class="app-header__right">
      <span v-if="showDevBadge" class="dev-badge">开发模式</span>
      <span class="app-header__user">{{ userStore.username }}</span>
      <el-button type="primary" plain class="app-header__logout" @click="onLogout">
        退出
      </el-button>
    </div>
  </header>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { computed } from 'vue'
import { useUserStore } from '@/stores/user'
import { ElMessageBox } from 'element-plus'

defineProps({
  title: { type: String, default: '' },
})

const router = useRouter()
const userStore = useUserStore()
const showDevBadge = computed(() => import.meta.env.DEV && userStore.isAdmin)

async function onLogout() {
  try {
    await ElMessageBox.confirm('确定退出登录？', '提示', {
      type: 'warning',
      confirmButtonText: '退出',
      cancelButtonText: '取消',
    })
    await userStore.logout()
    router.push({ name: 'login' })
  } catch {
    /* cancel */
  }
}
</script>

<style scoped lang="scss">
.app-header {
  height: 56px;
  padding: 0 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fff;
  border-bottom: 1px solid $border-color;
  flex-shrink: 0;
}

.app-header__title {
  font-size: 1rem;
  font-weight: 600;
  color: $text-primary;
}

.app-header__right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.dev-badge {
  position: fixed;
  right: 18px;
  top: 12px;
  z-index: 20;
  border: 1px solid rgba(22, 93, 255, 0.3);
  background: #e8f3ff;
  color: $brand;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
}

.app-header__user {
  font-size: 0.857rem;
  color: $text-secondary;
}

.app-header__logout {
  border-radius: $radius-base;
}
</style>
