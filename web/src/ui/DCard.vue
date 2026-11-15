<script setup lang="ts">
/* DCard —— 仪表盘卡片容器。
   统一：标题行（可带右侧操作）、内容区、可选点击进入。
   点击用 emits 交给父组件处理路由，卡片自己不知道"去哪"。 */
withDefaults(
  defineProps<{
    title?: string
    hint?: string
    clickable?: boolean
    tone?: 'default' | 'primary' | 'red' | 'green' | 'amber'
  }>(),
  { title: '', hint: '', clickable: false, tone: 'default' }
)
defineEmits<{ (e: 'open'): void }>()
</script>

<template>
  <section
    class="card"
    :class="[{ clickable }, 'tone-' + tone]"
    :role="clickable ? 'button' : undefined"
    :tabindex="clickable ? 0 : undefined"
    @click="clickable && $emit('open')"
    @keydown.enter="clickable && $emit('open')"
    @keydown.space.prevent="clickable && $emit('open')"
  >
    <header v-if="title || $slots.actions" class="card-head">
      <h3 v-if="title">{{ title }}</h3>
      <div v-if="$slots.actions" class="actions" @click.stop><slot name="actions" /></div>
    </header>
    <div class="card-body"><slot /></div>
    <footer v-if="hint" class="card-hint">{{ hint }}</footer>
  </section>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
  border: 1px solid var(--c-border);
  border-radius: var(--r-md);
  background: var(--c-surface);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  transition: border-color var(--dur-1) var(--ease), transform var(--dur-1) var(--ease);
}
.card.clickable { cursor: pointer; }
.card.clickable:hover { border-color: var(--c-border-strong); }
.card.clickable:active { transform: scale(0.995); }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  min-height: 20px;
}
.card-head h3 {
  margin: 0;
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--c-fg-muted);
  letter-spacing: 0.02em;
}
.actions { display: flex; gap: var(--sp-1); }
.card-body { min-width: 0; }
.card-hint {
  font-size: var(--fs-xs);
  color: var(--c-fg-faint);
  line-height: 1.5;
}
.tone-primary { border-color: color-mix(in srgb, var(--c-primary) 30%, transparent); }
.tone-red { border-color: color-mix(in srgb, var(--c-red) 26%, transparent); }
</style>
