<template>
  <div class="login">
    <div class="panel card">
      <div class="panel__title">登录</div>
      <div class="panel__desc text-muted">使用系统账号登录（开发模式可仅输入用户名）</div>

      <el-form :model="form" @submit.prevent>
        <el-form-item label="用户名">
          <el-input v-model="form.username" placeholder="请输入用户名" autocomplete="username" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" type="password" show-password placeholder="请输入密码" autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role" style="width: 100%">
            <el-option label="管理员" value="admin" />
            <el-option label="普通用户" value="user" />
          </el-select>
        </el-form-item>
        <el-button type="primary" style="width: 100%" @click="login">进入系统</el-button>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { reactive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const form = reactive({
  username: '',
  password: '',
  role: 'admin',
})

async function login() {
  const name = (form.username || '').trim()
  if (!name) return ElMessage.warning('请输入用户名')
  try {
    await userStore.setSession(name, [form.role], form.password || '')
  } catch (err) {
    const msg = err.response?.data?.message || '登录失败'
    return ElMessage.error(msg)
  }
  const next = typeof route.query.next === 'string' && route.query.next ? route.query.next : '/'
  router.replace(next)
}
</script>

<style scoped lang="scss">
.login {
  height: 100%;
  display: grid;
  place-items: center;
  padding: 24px;
}

.panel {
  width: min(420px, 100%);
  padding: 20px;
}

.panel__title {
  font-size: 18px;
  font-weight: 700;
}

.panel__desc {
  margin: 6px 0 16px;
}
</style>

