<template>
  <div v-if="project" class="tab">
    <div id="sec-basic" class="sec">
      <div class="sec__title">基本信息</div>
      <el-form :model="local" label-width="120px" :disabled="readonly" class="form">
        <el-form-item label="项目代号">
          <el-input v-model="local.project_code" />
        </el-form-item>
        <el-form-item label="项目名称">
          <el-input v-model="local.project_name" disabled />
        </el-form-item>

        <div class="grid2">
          <el-form-item label="采购类别">
            <el-radio-group v-model="local.tender.category">
              <el-radio label="外购" />
              <el-radio label="外包" />
            </el-radio-group>
          </el-form-item>
          <el-form-item label="执行方式">
            <el-radio-group v-model="local.tender.exec_mode">
              <el-radio label="合同" />
              <el-radio label="非合同" />
            </el-radio-group>
          </el-form-item>
        </div>

        <div class="items">
          <div class="items__head">
            <div class="items__title">采购品</div>
            <el-button v-if="!readonly" size="small" @click="addItem">新增</el-button>
          </div>
          <div v-for="(it, idx) in local.purchase_items" :key="idx" class="card item">
            <div class="item__head">
              <div class="item__title">采购品 {{ idx + 1 }}</div>
              <el-button v-if="!readonly && idx === local.purchase_items.length - 1 && local.purchase_items.length > 1" size="small" type="danger" plain @click="removeItem">
                删除
              </el-button>
            </div>
            <div class="grid2">
              <el-form-item label="采购品名称" required>
                <el-input v-model="it.name" />
              </el-form-item>
              <el-form-item label="型号规格">
                <el-input v-model="it.modelSpec" />
              </el-form-item>
              <el-form-item label="单位">
                <el-input v-model="it.unit" />
              </el-form-item>
              <el-form-item label="数量">
                <el-input-number v-model="it.quantity" :min="1" controls-position="right" />
              </el-form-item>
              <el-form-item label="交付日期">
                <el-input v-model="it.deliveryText" placeholder="支持自由文本；可写 2026.4 / 合同签订后30日" />
              </el-form-item>
            </div>
          </div>
        </div>
      </el-form>
    </div>

    <div id="sec-files" class="sec">
      <div class="sec__title">文件</div>
      <el-form :model="local" label-width="120px" :disabled="readonly" class="form">
        <el-form-item label="技术协议">
          <el-radio-group v-model="local.tender.files.tech">
            <el-radio :label="true">有</el-radio>
            <el-radio :label="false">无</el-radio>
          </el-radio-group>
          <el-button v-if="local.tender.files.tech" link type="primary" @click="openFile('tech')">进入</el-button>
        </el-form-item>
        <el-form-item label="质保协议">
          <el-radio-group v-model="local.tender.files.warranty">
            <el-radio :label="true">有</el-radio>
            <el-radio :label="false">无</el-radio>
          </el-radio-group>
          <el-button v-if="local.tender.files.warranty" link type="primary" @click="openFile('warranty')">进入</el-button>
        </el-form-item>
        <el-form-item label="安全协议">
          <el-radio-group v-model="local.tender.files.safety">
            <el-radio :label="true">有</el-radio>
            <el-radio :label="false">无</el-radio>
          </el-radio-group>
          <el-button v-if="local.tender.files.safety" link type="primary" @click="openFile('safety')">进入</el-button>
        </el-form-item>
        <el-form-item label="保密协议">
          <el-radio-group v-model="local.tender.files.security">
            <el-radio :label="true">有</el-radio>
            <el-radio :label="false">无</el-radio>
          </el-radio-group>
          <el-button v-if="local.tender.files.security" link type="primary" @click="openFile('security')">进入</el-button>
        </el-form-item>
        <el-form-item label="验收准则">
          <el-radio-group v-model="local.tender.files.criteria">
            <el-radio :label="true">有</el-radio>
            <el-radio :label="false">无</el-radio>
          </el-radio-group>
          <el-button v-if="local.tender.files.criteria" link type="primary" @click="openFile('criteria')">进入</el-button>
        </el-form-item>
      </el-form>
    </div>

    <div id="sec-plan-tender" class="sec">
      <div class="sec__title">挂网信息</div>
      <el-form :model="local" label-width="120px" :disabled="readonly" class="form">
        <div class="grid2">
          <el-form-item label="采购计划总表序号">
            <el-input v-model="local.tender.plan_table_no" />
          </el-form-item>
          <el-form-item label="采购计划金额（万元）">
            <el-input-number v-model="local.tender.plan_amount_wan" :min="0" controls-position="right" />
          </el-form-item>
          <el-form-item label="挂网单编号">
            <el-input v-model="local.tender.tender_no" />
          </el-form-item>
          <el-form-item label="挂网结束日期">
            <el-date-picker v-model="local.tender.tender_end_date" type="date" value-format="YYYY-MM-DD" />
          </el-form-item>
          <el-form-item label="采购风险">
            <el-checkbox-group v-model="local.tender.risks">
              <el-checkbox label="进度风险" />
              <el-checkbox label="技术风险" />
              <el-checkbox label="质量风险" />
              <el-checkbox label="成本风险" />
            </el-checkbox-group>
          </el-form-item>
          <el-form-item label="规避措施">
            <el-input v-model="local.tender.mitigation" />
          </el-form-item>
        </div>

        <el-form-item label="验收方式">
          <div class="checks">
            <el-checkbox v-model="local.tender.accept_methods.source">源地验收</el-checkbox>
            <el-checkbox v-model="local.tender.accept_methods.arrival">到货验收</el-checkbox>
            <el-checkbox v-model="local.tender.accept_methods.inhouse">入所验收</el-checkbox>
            <el-checkbox v-model="local.tender.accept_methods.install">安装调试验收</el-checkbox>
            <el-checkbox v-model="local.tender.accept_methods.warranty">质保到期验收</el-checkbox>
          </div>
        </el-form-item>
      </el-form>
    </div>

    <div id="sec-result" class="sec">
      <div class="sec__title">挂网结果</div>

      <div class="method">
        <div class="method__label">采购方式</div>
        <el-select v-model="local.tender.purchase_method" :disabled="readonly" style="width: 180px">
          <el-option label="网超" value="网超" />
          <el-option label="询价" value="询价" />
          <el-option label="暂定价" value="暂定价" />
          <el-option label="招标" value="招标" />
        </el-select>
        <el-button v-if="!readonly" size="small" @click="saveTenderOnly">提交</el-button>
      </div>

      <div v-if="local.tender.purchase_method === '询价'" class="result">
        <el-table :data="local.tender.quotes" style="width: 100%" table-layout="fixed">
          <el-table-column label="供方名称" min-width="200">
            <template #default="{ row }">
              <el-input v-model="row.supplier_name" :disabled="readonly" />
            </template>
          </el-table-column>
          <el-table-column label="合格供方编号" width="140">
            <template #default="{ row }">
              <el-input v-model="row.qualified_no" :disabled="readonly" />
            </template>
          </el-table-column>
          <el-table-column label="报价（万元）" width="140">
            <template #default="{ row }">
              <el-input-number v-model="row.price_wan" :disabled="readonly" :min="0" controls-position="right" style="width: 100%" />
            </template>
          </el-table-column>
          <el-table-column label="联系人" width="140">
            <template #default="{ row }">
              <el-input v-model="row.contact" :disabled="readonly" />
            </template>
          </el-table-column>
          <el-table-column label="联系电话" width="160">
            <template #default="{ row }">
              <el-input v-model="row.phone" :disabled="readonly" />
            </template>
          </el-table-column>
          <el-table-column v-if="!readonly" label="操作" width="90" align="center">
            <template #default="{ $index }">
              <el-button link type="primary" @click="addQuote($index)">+</el-button>
              <el-button link type="danger" :disabled="local.tender.quotes.length <= 1" @click="removeQuote($index)">-</el-button>
            </template>
          </el-table-column>
        </el-table>

        <div class="grid2 mt12">
          <el-form :model="local" label-width="120px" :disabled="readonly" class="form">
            <el-form-item label="推荐供应商">
              <el-select v-model="local.tender.recommended_supplier_name" style="width: 100%" clearable>
                <el-option v-for="n in supplierNames" :key="n" :label="n" :value="n" />
              </el-select>
            </el-form-item>
            <el-form-item label="最终供方">
              <el-select v-model="local.tender.final_supplier_name" style="width: 100%" clearable>
                <el-option v-for="n in supplierNames" :key="n" :label="n" :value="n" />
              </el-select>
            </el-form-item>
          </el-form>
        </div>
      </div>

      <div v-else-if="local.tender.purchase_method === '网超'" class="result">
        <el-form :model="local" label-width="120px" :disabled="readonly" class="form">
          <el-form-item label="供方名称">
            <el-input v-model="local.tender.ecom.supplier_text" type="textarea" :rows="2" />
          </el-form-item>
        </el-form>

        <el-table :data="ecomRows" style="width: 100%" table-layout="fixed">
          <el-table-column label="采购品名称" min-width="220">
            <template #default="{ row }">{{ row.name }}</template>
          </el-table-column>
          <el-table-column label="数量" width="90" align="center">
            <template #default="{ row }">{{ row.quantity }}</template>
          </el-table-column>
          <el-table-column label="单价" width="140">
            <template #default="{ row }">
              <el-input-number v-model="row.unitPrice" :disabled="readonly" :min="0" controls-position="right" style="width: 100%" />
            </template>
          </el-table-column>
          <el-table-column label="合计" width="140" align="right">
            <template #default="{ row }">{{ (row.unitPrice || 0) * (row.quantity || 0) }}</template>
          </el-table-column>
        </el-table>
        <div class="ecomTotal text-muted">合计：{{ ecomTotal }}</div>
      </div>

      <div v-else class="placeholder text-muted">还在开发中</div>
    </div>

    <div v-if="!readonly" class="saveDock">
      <el-button size="small" @click="saveTenderOnly">保存挂网信息</el-button>
      <el-button v-if="local.tender.purchase_method === '询价'" size="small" @click="saveQuotes">保存报价与供方</el-button>
      <el-button v-if="local.tender.purchase_method === '网超'" size="small" @click="saveEcom">保存挂网结果</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useProjectsStore } from '@/stores/projects'
import { deepClone } from '@/utils/clone'

const props = defineProps({
  project: { type: Object, required: true },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['saved'])

const route = useRoute()
const router = useRouter()
const projectsStore = useProjectsStore()

const local = reactive(deepClone(props.project))

watch(
  () => props.project,
  (p) => Object.assign(local, deepClone(p)),
  { deep: true }
)

const supplierNames = computed(() => {
  const names = local.tender.quotes.map((q) => (q.supplier_name || '').trim()).filter(Boolean)
  return Array.from(new Set(names))
})

const ecomRows = computed(() => {
  const rows = local.purchase_items.map((it, idx) => {
    const r = local.tender.ecom.rows[idx] || { unitPrice: null }
    if (!local.tender.ecom.rows[idx]) local.tender.ecom.rows[idx] = r
    return { name: it.name || `采购品 ${idx + 1}`, quantity: it.quantity || 0, unitPrice: r.unitPrice }
  })
  return rows
})

const ecomTotal = computed(() => {
  return ecomRows.value.reduce((sum, r) => sum + (Number(r.unitPrice) || 0) * (Number(r.quantity) || 0), 0)
})

function addItem() {
  local.purchase_items.push({ name: '', modelSpec: '', unit: '', quantity: 1, deliveryText: '' })
}
function removeItem() {
  local.purchase_items.pop()
}

function addQuote(i) {
  local.tender.quotes.splice(i + 1, 0, { supplier_name: '', qualified_no: '', price_wan: null, contact: '', phone: '' })
}
function removeQuote(i) {
  if (local.tender.quotes.length <= 1) return
  local.tender.quotes.splice(i, 1)
}

function setDefaultRecommendIfEmpty() {
  const rows = local.tender.quotes
    .map((q) => ({ name: (q.supplier_name || '').trim(), price: Number(q.price_wan) }))
    .filter((x) => x.name && Number.isFinite(x.price))
  if (!rows.length) return
  rows.sort((a, b) => a.price - b.price)
  if (!local.tender.recommended_supplier_name) local.tender.recommended_supplier_name = rows[0].name
  if (!local.tender.final_supplier_name) local.tender.final_supplier_name = rows[0].name
}

function persist(msg) {
  projectsStore.saveProject(deepClone(local))
  emit('saved', msg)
}

function saveTenderOnly() {
  persist('已保存挂网信息')
}

function saveQuotes() {
  setDefaultRecommendIfEmpty()
  persist('已保存报价与供方')
}

function saveEcom() {
  persist('已保存挂网结果')
}

function openFile(kind) {
  router.push({
    name: 'projectFile',
    params: { id: local.id, kind },
    query: { from: 'tender', ro: props.readonly ? '1' : undefined, tab: route.query.tab || 'tender' },
  })
}
</script>

<style scoped lang="scss">
.sec {
  scroll-margin-top: 88px;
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

.items {
  margin-top: 12px;
}

.items__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.items__title {
  font-weight: 700;
}

.item {
  padding: 12px;
  margin-bottom: 10px;
}

.item__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.item__title {
  font-weight: 700;
}

.checks {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.method {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.method__label {
  font-size: 12px;
  color: $text-secondary;
}

.mt12 {
  margin-top: 12px;
}

.ecomTotal {
  margin-top: 10px;
  text-align: right;
}

.saveDock {
  position: fixed;
  left: 16px;
  bottom: 16px;
  display: grid;
  gap: 8px;
  width: 140px;
}

@media (max-width: 960px) {
  .grid2 {
    grid-template-columns: 1fr;
  }
  .saveDock {
    position: static;
    width: auto;
    margin-top: 12px;
  }
}
</style>

