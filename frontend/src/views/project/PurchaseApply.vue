<template>
  <div class="wrap">
    <div class="card head">
      <div class="head__title">采购申请表</div>
      <div class="head__actions">
        <el-button plain @click="back">返回挂网管理</el-button>
      </div>
    </div>

    <div class="card body">
      <div class="text-muted">按需求：此页将分左右两列展示「只读带出」与「可编辑新增信息」，并将“打印采购申请表”放到顶部面包屑下拉。</div>
    </div>
  </div>
</template>

<script setup>
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

function back() {
  router.push({ name: 'projectEdit', params: { id: route.params.id }, query: { tab: 'tender' } })
}
</script>

<style scoped lang="scss">
.wrap {
  display: grid;
  gap: 12px;
}

.head {
  padding: 12px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.head__title {
  font-weight: 800;
}

.body {
  padding: 16px;
  min-height: 220px;
}
</style>

