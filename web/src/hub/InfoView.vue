<template>
  <!-- 文章：英语/单词文章 下最近的几篇，点开读 -->
  <div class="card">
    <div class="card-head">
      <span>文章学习</span>
      <span class="tag">{{ articles.length }} 篇</span>
    </div>
    <div v-if="!articles.length" class="empty">
      还没有文章<br>
      <span style="font-size:11.5px">hermes 的 `word_article.py` 每天生成到 `英语/单词文章/`</span>
    </div>
    <template v-else>
      <div class="info-tabs">
        <button
          v-for="(a, i) in articles"
          :key="a.path"
          class="info-tab"
          :class="{ active: curArt === i }"
          @click="pickArt(i)"
        >{{ a.date || a.name }}</button>
      </div>
      <div v-if="curArticle" class="info-article">
        <div class="info-art-title">{{ curArticle.name }}</div>
        <div class="info-art-body">{{ curArticle.text }}</div>
      </div>
    </template>
  </div>

  <!-- 视频推荐：可跳转 -->
  <div class="card">
    <div class="card-head">
      <span>视频推荐</span>
      <span class="tag">{{ videos.length }} 条</span>
    </div>
    <div v-if="!videos.length" class="empty">
      还没有推荐<br>
      <span style="font-size:11.5px">在 Obsidian 的 `英语/推荐视频.md` 里按 `- [标题](链接)` 加，这里就会出现</span>
    </div>
    <div v-else class="info-videos">
      <a
        v-for="(v, i) in videos"
        :key="i"
        class="info-video"
        :href="v.url"
        target="_blank"
        rel="noopener noreferrer"
      >
        <span class="info-video-ico">▶</span>
        <span class="info-video-title">{{ v.title }}</span>
        <span v-if="v.source" class="info-video-src">{{ v.source }}</span>
      </a>
    </div>
    <div class="scroll-hint">点条目在新标签页打开 · 来源：Obsidian `英语/推荐视频.md`</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { apiHub, showToast } from './hubStore'

defineOptions({ name: 'InfoView' })

const articles = ref<any[]>([])
const videos = ref<any[]>([])
const curArt = ref(0)

const curArticle = computed(() => articles.value[curArt.value] || null)

async function pickArt(i: number) {
  curArt.value = i
  const a = articles.value[i]
  if (a && !a.text) {
    try {
      const j: any = await apiHub('/info/article?rel=' + encodeURIComponent(a.path))
      a.text = j.text || ''
    } catch (e: any) {
      showToast('读文章失败：' + (e && e.message ? e.message : ''))
    }
  }
}

async function load() {
  try {
    const j: any = await apiHub('/info')
    articles.value = j.articles || []
    videos.value = j.videos || []
    if (articles.value.length) await pickArt(0)
  } catch (e: any) {
    showToast('读信息学习失败：' + (e && e.message ? e.message : ''))
  }
}

onMounted(load)
</script>

<style scoped>
.info-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.info-tab {
  border: 1px solid rgba(37, 74, 52, .18); background: rgba(255, 255, 255, .6);
  border-radius: 999px; cursor: pointer; padding: 3px 10px;
  font-family: inherit; font-size: 12px; color: var(--fg); transition: all .15s;
}
.info-tab.active { background: var(--primary); border-color: var(--primary); color: #fff; }

.info-article { border-top: 1px dashed rgba(37, 74, 52, .1); padding-top: 8px; }
.info-art-title { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
.info-art-body {
  white-space: pre-wrap; font-size: 13px; line-height: 1.75;
  max-height: 52vh; overflow-y: auto; padding-right: 4px;
}

.info-videos { display: flex; flex-direction: column; gap: 6px; }
.info-video {
  display: flex; align-items: center; gap: 9px;
  padding: 8px 10px; border-radius: 9px;
  border: 1px solid rgba(37, 74, 52, .12); background: rgba(255, 255, 255, .55);
  text-decoration: none; color: var(--fg); transition: all .15s;
}
.info-video:hover { border-color: var(--primary); background: rgba(63, 145, 96, .07); }
.info-video-ico {
  flex-shrink: 0; width: 22px; height: 22px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  background: rgba(63, 145, 96, .12); color: var(--primary); font-size: 10px;
}
.info-video-title { flex: 1; font-size: 13px; }
.info-video-src { flex-shrink: 0; font-size: 10.5px; color: var(--muted); }

.scroll-hint { margin-top: 8px; font-size: 11px; color: var(--muted); text-align: center; line-height: 1.5; }
</style>
