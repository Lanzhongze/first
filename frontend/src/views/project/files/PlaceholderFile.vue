<template>
  <div class="wrap">
    <div class="text-muted">占位页：{{ kind }}（后续可按需求补齐正文表单与保存逻辑）</div>
  </div>
</template>

<script setup>
defineProps({
  projectId: { type: String, required: true },
  readonly: { type: Boolean, default: false },
  from: { type: String, default: 'tender' },
  kind: { type: String, default: '' },
})
</script>

<style scoped lang="scss">
.wrap {
  min-height: 160px;
}
</style>

