<script setup lang="ts">
/* DStat —— 仪表盘上的一个「数字块」。
   只做三件事：显示数字、显示单位、显示说明。不带任何业务逻辑。
   卡片布局由父组件决定，避免这个组件变成又一个"万能卡片"。 */
defineProps<{
  value: string | number
  unit?: string
  label: string
  tone?: 'default' | 'primary' | 'red' | 'green' | 'amber'
}>()
</script>

<template>
  <div class="stat" :class="'tone-' + (tone || 'default')">
    <div class="stat-num">
      <span class="v">{{ value }}</span>
      <span v-if="unit" class="u">{{ unit }}</span>
    </div>
    <div class="stat-label">{{ label }}</div>
  </div>
</template>

<style scoped>
.stat {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  min-width: 0;
}
.stat-num {
  display: flex;
  align-items: baseline;
  gap: 3px;
  line-height: 1;
}
.v {
  font-size: var(--fs-xl);
  font-weight: 650;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--c-fg);
}
.u {
  font-size: var(--fs-xs);
  color: var(--c-fg-faint);
}
.stat-label {
  font-size: var(--fs-xs);
  color: var(--c-fg-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tone-primary .v { color: var(--c-primary); }
.tone-red .v { color: var(--c-red); }
.tone-green .v { color: var(--c-green); }
.tone-amber .v { color: var(--c-amber); }
</style>
