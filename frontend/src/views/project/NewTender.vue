<template>
  <div class="wrap">
    <div class="card head">
      <div>
        <div class="head__title">新建挂网管理</div>
        <div class="head__desc text-muted">提交后生成一条记录，状态为「挂网中」</div>
      </div>
      <div class="head__actions">
        <el-button plain @click="back">返回</el-button>
      </div>
    </div>

    <div class="card body">
      <el-form ref="formRef" :model="form" label-width="120px" class="form">
        <el-form-item label="项目代号" required>
          <el-input v-model="form.project_code" placeholder="从项目库选择/输入（演示版可直接填）" />
        </el-form-item>
        <el-form-item label="采购品名称" required>
          <el-input v-model="form.purchase_item_name" placeholder="例如：复印纸" />
        </el-form-item>
        <el-form-item label="挂网结束日期" required>
          <el-date-picker v-model="form.tender_end_date" type="date" placeholder="选择日期" value-format="YYYY-MM-DD" />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="saving" @click="submit">提交</el-button>
          <el-button @click="reset">重置</el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useProjectsStore } from '@/stores/projects'

const router = useRouter()
const projectsStore = useProjectsStore()

const saving = ref(false)
const formRef = ref()
const form = reactive({
  project_code: '',
  purchase_item_name: '',
  tender_end_date: '',
})

function back() {
  router.push({ name: 'home' })
}

function reset() {
  form.project_code = ''
  form.purchase_item_name = ''
  form.tender_end_date = ''
}

async function submit() {
  const code = (form.project_code || '').trim()
  const name = (form.purchase_item_name || '').trim()
  const end = form.tender_end_date
  if (!code) return ElMessage.warning('请填写项目代号')
  if (!name) return ElMessage.warning('请填写采购品名称')
  if (!end) return ElMessage.warning('请选择挂网结束日期')

  saving.value = true
  try {
    const p = await projectsStore.create({
      project_code: code,
      purchase_item_name: name,
      tender_end_date: end,
    })
    if (!p?.id) throw new Error('创建失败')
    ElMessage.success('已提交，进入详情页')
    router.replace({ name: 'projectEdit', params: { id: p.id }, query: { tab: 'tender' } })
  } catch (err) {
    const msg = err.response?.data?.message || err.message || '提交失败'
    ElMessage.error(msg)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.wrap {
  display: grid;
  gap: 12px;
}

.head {
  padding: 14px 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.head__title {
  font-weight: 800;
}

.head__desc {
  margin-top: 4px;
  font-size: 12px;
}

.body {
  padding: 16px;
}

.form {
  max-width: 720px;
}
</style>

