<script setup>
import { computed, ref } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  currentWeek: Boolean,
  keyword: { type: String, default: '' },
  priorities: { type: Array, default: () => [] },
  statuses: { type: Array, default: () => [] },
  ddl: { type: String, default: 'all' },
})

const emit = defineEmits([
  'update:keyword',
  'update:priorities',
  'update:statuses',
  'update:ddl',
  'clear',
])

const expanded = ref(false)

const PRIORITIES = ['P0', 'P1', 'P2']
const STATUSES = [
  { value: 'todo', label: '未开始' },
  { value: 'doing', label: '进行中' },
  { value: 'done', label: '已完成' },
  { value: 'blocked', label: '受阻' },
]
const DDL_FILTERS = [
  { value: 'all', label: '全部' },
  { value: 'has', label: '有截止' },
  { value: 'none', label: '无截止' },
  { value: 'today', label: '今天' },
  { value: 'overdue', label: '已过期' },
]

const hasFilters = computed(() => {
  return (
    props.keyword ||
    props.priorities.length > 0 ||
    props.statuses.length > 0 ||
    props.ddl !== 'all'
  )
})

function togglePriority(p) {
  const next = [...props.priorities]
  const i = next.indexOf(p)
  if (i >= 0) next.splice(i, 1)
  else next.push(p)
  emit('update:priorities', next)
}

function toggleStatus(s) {
  const next = [...props.statuses]
  const i = next.indexOf(s)
  if (i >= 0) next.splice(i, 1)
  else next.push(s)
  emit('update:statuses', next)
}

function setDdl(value) {
  emit('update:ddl', value)
}

const extraCount = computed(() => props.statuses.length + Number(['has', 'none'].includes(props.ddl)))
</script>

<template>
  <div class="filters">
    <label class="filter-search">
      <Icon name="search" :size="17" />
      <input type="search" :value="keyword" :placeholder="currentWeek ? '搜索本周任务' : '搜索所选周任务'" aria-label="搜索所选周任务"
        @input="emit('update:keyword', $event.target.value)" />
    </label>
    <div class="filter-chips">
      <button v-for="p in PRIORITIES" :key="p" class="filter-chip" :aria-pressed="priorities.includes(p)"
        @click="togglePriority(p)"><i :class="p"></i>{{ p }}</button>
      <span class="separator"></span>
      <button class="filter-chip" :aria-pressed="ddl === 'today'" @click="setDdl(ddl === 'today' ? 'all' : 'today')">今天到期</button>
      <button class="filter-chip" :aria-pressed="ddl === 'overdue'" @click="setDdl(ddl === 'overdue' ? 'all' : 'overdue')">已逾期</button>
      <button class="filter-toggle" :aria-expanded="expanded" :class="{ on: extraCount }" @click="expanded = !expanded">
        <Icon name="filter" :size="16" />筛选{{ extraCount || '' }}
      </button>
      <button v-if="hasFilters" class="filter-clear" @click="emit('clear')">清除</button>
    </div>
  </div>
  <div v-if="expanded" class="filter-panel">
    <div class="filter-section">
      <span>状态</span>
      <div class="filter-row">
        <button v-for="s in STATUSES" :key="s.value" class="filter-chip"
          :aria-pressed="statuses.includes(s.value)" @click="toggleStatus(s.value)">{{ s.label }}</button>
      </div>
    </div>
    <div class="filter-section">
      <span>截止时间</span>
      <div class="filter-row">
        <button v-for="d in DDL_FILTERS" :key="d.value" class="filter-chip"
          :aria-pressed="ddl === d.value" @click="setDdl(d.value)">{{ d.label }}</button>
      </div>
    </div>
  </div>
</template>
